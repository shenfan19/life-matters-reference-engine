"""The third shell of ADR 0185: the tests call vh_core directly.

They check the contract of a run, not the physiology — what a readout should be is
the model library's business and is judged by `judge`, not here.
"""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'plugins/virtual_human'))

vh_core = pytest.importorskip('vh_core', reason='the virtual human plugin is not present')
from vh_core import diff as vh_diff            # noqa: E402
from vh_core import presets, runs, simulate    # noqa: E402


@pytest.fixture(scope='module')
def tmp_runs(tmp_path_factory):
    return tmp_path_factory.mktemp('vh_runs')


def test_the_reference_presets_load_and_name_the_base_body():
    ids = {p['id']: p for p in presets.listing()}
    assert 'ref_male_35' in ids and 'ref_female_35' in ids
    for p in ids.values():
        assert p.get('error') is None
        assert p['systems'] == 14, 'the base body is the fourteen system components (ADR 0186)'


def test_a_run_lands_as_the_directory_the_contract_describes(tmp_runs):
    r = simulate.run_preset('ref_male_35', days=30, root=tmp_runs)
    d = pathlib.Path(r['dir'])
    for name in ('manifest.json', 'readouts.csv', 'panel.json', 'scenario.yaml'):
        assert (d / name).is_file(), f'a run must hold {name}'
    assert r['identity']['engine_commit'], 'a run says which engine made it'
    assert r['identity']['models_commit'], 'a run says which model library made it'
    assert len(r['identity']['components']) == 15, 'the sha256 of every component plus the inputs'
    assert all(r['identity']['components'].values())


def test_the_run_id_is_the_hash_of_what_decides_the_numbers(tmp_runs):
    a = simulate.run_preset('ref_male_35', days=30, root=tmp_runs)
    b = simulate.run_preset('ref_male_35', days=30, root=tmp_runs)
    assert b['reused'] and a['run_id'] == b['run_id'], 'nothing changed, so the id does not change'
    c = simulate.run_preset('ref_male_35', days=31, root=tmp_runs)
    assert c['run_id'] != a['run_id'], 'a different schedule is a different run'


def test_the_readout_table_round_trips_exactly(tmp_runs):
    r = simulate.run_preset('ref_male_35', days=30, root=tmp_runs)
    s = runs.series(r['run_id'], vars_=['body_weight'], plan='main', root=tmp_runs)
    assert len(s['body_weight']) == 30
    assert s['body_weight'][0] == r['panel']['main']['body_weight']['start']
    assert s['body_weight'][-1] == r['panel']['main']['body_weight']['end']


def test_diff_reports_that_two_bodies_are_comparable_and_which_inputs_differ(tmp_runs):
    a = simulate.run_preset('ref_male_35', days=30, root=tmp_runs)
    b = simulate.run_preset('ref_female_35', days=30, root=tmp_runs)
    d = vh_diff.compare(a['run_id'], b['run_id'], root=tmp_runs)
    assert d['identity']['comparable'], 'same components, same days: comparable'
    assert d['identity']['inputs_changed'], 'the female preset sets a maintenance intake'
    assert not d['identity']['components_changed'], 'the same body files'
    assert d['n_readouts_moved'] > 0
    assert d['verdict']['judged'] is False, 'neither run was judged'


def test_a_relative_move_against_a_zero_baseline_is_not_reported_as_a_ratio(tmp_runs):
    a = simulate.run_preset('ref_male_35', days=30, root=tmp_runs)
    b = simulate.run_preset('ref_female_35', days=30, root=tmp_runs)
    rows = vh_diff.compare(a['run_id'], b['run_id'], root=tmp_runs)['readouts']
    for r in rows:
        if r.get('rel') is not None:
            assert abs(r['rel']) <= 10.0
    assert rows and (rows[0].get('rel') is None or abs(rows[0]['rel']) <= 10.0)


# -- judging --------------------------------------------------------------------

def _spec_present():
    from vh_core import judge
    return (judge.spec_dir() / 'vh_expect_p.yaml').is_file()


needs_spec = pytest.mark.skipif(not _spec_present(),
                                reason='the P expectations are not in the model library')


@needs_spec
def test_the_male_reference_is_judged_against_every_card_that_has_an_interval(tmp_runs):
    from vh_core import judge
    r = simulate.run_preset('ref_male_35', days=120, root=tmp_runs)
    panel = r['panel']['main']
    base = simulate.run_reference(r['identity']['systems'], 120, 1.0, 'male', root=tmp_runs)
    v = judge.judge_p(panel, 'male', baseline=base['panel']['main'],
                      series=runs.series(r['run_id'], plan='main', root=tmp_runs))
    c = v['counts']
    assert c['pass'] + c['fail'] + c['marginal'] > 40, 'most of the panel must be judgeable'
    assert c['no_interval'] == 0, 'every card either has an interval, a closure or a gap'


@needs_spec
def test_a_card_with_no_female_interval_is_judged_and_says_so(tmp_runs):
    """The expectation file gives a female interval only where one differs; the rest
    carry the male interval over. Carrying over must be judged, and must be visible:
    for body composition it is a hole in the expectations, not a verdict on the body."""
    from vh_core import judge
    r = simulate.run_preset('ref_female_35', days=120, root=tmp_runs)
    base = simulate.run_reference(r['identity']['systems'], 120, 1.0, 'female', root=tmp_runs)
    v = judge.judge_p(r['panel']['main'], 'female', baseline=base['panel']['main'],
                      series=runs.series(r['run_id'], plan='main', root=tmp_runs))
    carried = [c for c in v['checks'] if c.get('band_from') == 'male']
    assert carried, 'the female panel leans on carried-over intervals'
    assert all(c['status'] != 'no_interval' for c in v['checks'])


@needs_spec
def test_a_conservation_check_is_evaluated_over_the_window_not_the_end_value(tmp_runs):
    """`sum(...)`, `delta_x` and `drift(x)` need the series; given only the panel they
    would silently collapse to one step."""
    from vh_core import judge
    r = simulate.run_preset('ref_male_35', days=120, root=tmp_runs)
    series = runs.series(r['run_id'], plan='main', root=tmp_runs)
    v = judge.judge_p(r['panel']['main'], 'male', series=series,
                      baseline=simulate.run_reference(r['identity']['systems'], 120, 1.0,
                                                      'male', root=tmp_runs)['panel']['main'])
    closures = [c for c in v['checks'] if c.get('rhs') is not None or c.get('abs_max') is not None]
    assert closures, 'the P group states conservation checks'
    assert any(c['status'] in ('pass', 'fail') for c in closures), 'they must evaluate'
    unevaluated = [c for c in v['checks']
                   if c['status'] == 'gap' and 'cannot evaluate' in (c.get('note') or '')]
    assert not unevaluated, f'every check must evaluate or say why not: {unevaluated}'


# -- the S group ----------------------------------------------------------------

@needs_spec
def test_a_sweep_covers_the_reference_value_and_both_ends(tmp_runs):
    from vh_core import sweep as vh_sweep
    xs = vh_sweep.levels(0.0, 8000.0, 2500.0, per_side=4)
    assert xs[0] == 0.0 and xs[-1] == 8000.0
    assert 2500.0 in xs, 'every S readout is read as a change from the reference value'
    assert xs == sorted(xs) and len(set(xs)) == len(xs)


@needs_spec
def test_an_input_is_swept_with_the_components_that_read_it(tmp_runs):
    """An input of an optional component shows nothing moving on the base body alone,
    which reads as a dead input when it is really an absent component."""
    from vh_core import sweep as vh_sweep
    base = set(vh_sweep.assembly.BASE_SYSTEMS)
    assert set(vh_sweep.systems_for('energy_intake')) == base
    got = set(vh_sweep.systems_for('dietary_restraint'))
    assert 'appetite' in got, 'an appetite input needs the appetite component attached'
    assert base <= got


@needs_spec
def test_the_dead_readout_criterion_refuses_a_partial_sweep(tmp_runs):
    """It counts how many inputs move a readout, so on two sweeps every readout would
    look dead. It must say it cannot judge rather than report 61 dead readouts."""
    from vh_core import judge_s
    out = judge_s.dead_readouts([], {'body_weight': 0.5}, n_expected=29)
    assert out['judged'] is False and out['n_dead'] == 0
    assert 'not judged' in out['note']


@needs_spec
def test_sweeping_one_input_judges_its_card(tmp_runs):
    from vh_core import judge as vh_judge
    from vh_core import judge_s, sweep as vh_sweep
    card = {c['id']: c for c in vh_judge.load_spec('s')}['S05']        # sodium
    rng = card['range']
    run = vh_sweep.sweep(card['input'], rng['lo'], rng['hi'],
                         vh_sweep.systems_for(card['input']), days=120,
                         per_side=2, root=tmp_runs)
    res = judge_s.judge_card(card, run)
    assert res['input'] == 'sodium_g'
    assert res['readouts'], 'the card names readouts'
    bp = [r for r in res['readouts'] if r['var'] == 'systolic_bp']
    assert bp and bp[0]['direction_expected'] == 'up'
    assert bp[0]['status'] in ('pass', 'fail')
    assert bp[0].get('direction_seen') == 'up', 'more sodium raises blood pressure'


# -- the D group ----------------------------------------------------------------

@needs_spec
def test_a_dose_arm_puts_its_input_back_when_the_dose_ends(tmp_runs):
    """A plan segment that runs out does not put its input back — the engine holds the
    last level — so a five-day exposure went on for the whole run and the acute
    infection card was judged for not clearing an infection it was still being given."""
    from vh_core import disease, judge as vh_judge
    card = {c['id']: c for c in vh_judge.load_spec('d')}['D01']
    run = disease.run_card(card, root=tmp_runs, days=14)
    assert run['executable']
    segs = {p['id']: p['segs'] for p in run['identity']['plans']}
    arm = segs['pathogen_challenge@0']['pathogen_challenge']
    assert len(arm) == 2, 'the dose, and then the withdrawal'
    assert arm[0][1] == 5 and arm[1][0] == 6 and arm[1][1] == 14
    assert arm[1][2] == run['identity']['disease']['withdrawn_to']['pathogen_challenge']


@needs_spec
def test_a_protocol_the_core_does_not_know_is_not_run_and_says_so(tmp_runs):
    """Until the targets were structured, four cards set theirs in prose — "raised until
    BMI 33" — and were reported as not run, because running something else and calling it
    the card is the one unacceptable answer. The cards are executable now; the guard that
    refuses a protocol this core cannot follow is what still has to hold."""
    from vh_core import disease, judge as vh_judge, judge_d
    spec = {c['id']: c for c in vh_judge.load_spec('d')}
    assert {c['protocol'] for c in spec.values()} <= {'sustained', 'two_stage'}
    card = dict(spec['D06'], protocol='by_hand')
    out = disease.run_card(card, root=tmp_runs)
    assert out['executable'] is False and 'does not know the protocol' in out['why']
    v = judge_d.not_run(card, out)
    assert v['status'] == 'not run' and v['counts']['pass'] == 0
    assert v['counts']['gap'] > 0, 'the cells are counted as unjudged, not as absent'


@needs_spec
def test_a_phase_dated_by_a_state_is_one_day_not_a_stretch(tmp_runs):
    """The thyroid peak holds its defining interval for 1821 days, over which the body
    gains 26 kg; taking the whole stretch passes the card's 2-to-5 kg cell for passing
    through it. Each phase of the expectation file names one day, so one day is used."""
    from vh_core import disease, judge as vh_judge, judge_d, runs as vh_runs
    card = {c['id']: c for c in vh_judge.load_spec('d')}['D08']
    run = disease.run_card(card, root=tmp_runs, days=400)
    series = vh_runs.series(run['run_id'], root=tmp_runs)
    v = judge_d.judge_card(card, run, series)
    peak = [p for p in v['phases'] if p['phase'] == 'peak'][0]
    assert peak['window']['by'] == 'readout'
    assert peak['window']['hi'] - peak['window']['lo'] == 1, 'a state is a day, not a stretch'
    assert peak['window']['picked'] == 'the worst day of the phase'


@needs_spec
def test_the_defining_readout_must_be_one_the_body_has(tmp_runs):
    """The thyroid card opens its subclinical phase with thyrotropin, which the body
    does not carry. Taking that as the definition left the whole phase unjudged and
    reported it as "this phase never happens", which says nothing about the body."""
    from vh_core import disease, judge as vh_judge, judge_d, runs as vh_runs
    card = {c['id']: c for c in vh_judge.load_spec('d')}['D08']
    run = disease.run_card(card, root=tmp_runs, days=400)
    series = vh_runs.series(run['run_id'], root=tmp_runs)
    v = judge_d.judge_card(card, run, series)
    onset = [p for p in v['phases'] if p['phase'] == 'onset'][0]
    assert onset['window']['lo'] is not None, 'the phase does happen'
    assert onset['window']['defined_by'] == 't3_level', 'not the readout the body lacks'


@needs_spec
def test_a_resolution_phase_is_held_not_merely_reached(tmp_runs):
    """C-reactive protein ran from 6 to 93 over the resolution window of the acute
    infection card, climbing, and passed "down below 10 by day 10 to 14" because it had
    been below 10 on the window's first day. Resolution is judged at the end."""
    from vh_core import judge_d
    assert 'resolution' in judge_d.HELD and 'chronic' in judge_d.HELD
    assert 'peak' in judge_d.REACHED and 'onset' in judge_d.REACHED
    series = {'arm': {'x': [1.0, 50.0, 99.0]}, 'ref': {'x': [1.0, 1.0, 1.0]}}
    win = {'plan': 'arm', 'lo': 0, 'hi': 3, 'by': 'day', 'days': [1.0, 3.0]}
    held = judge_d._cell({'var': 'x', 'lo': 0.0, 'hi': 10.0}, 'D', 'resolution', win, series, 1.0)
    reached = judge_d._cell({'var': 'x', 'lo': 0.0, 'hi': 10.0}, 'D', 'peak', win, series, 1.0)
    assert held['status'] == 'fail' and reached['status'] == 'pass'
    assert held['read_as'].startswith('held')


@needs_spec
def test_a_failing_cell_says_whether_the_size_or_the_timing_is_wrong(tmp_runs):
    """The two ways a disease cell fails call for quite different fixes, and a verdict
    that does not tell them apart sends the next round after the wrong one."""
    from vh_core import judge_d
    series = {'arm': {'x': [1.0, 2.0, 70.0, 120.0]}, 'ref': {'x': [1.0] * 4}}
    win = {'plan': 'arm', 'lo': 0, 'hi': 2, 'by': 'day', 'days': [1.0, 2.0]}
    row = judge_d._cell({'var': 'x', 'lo': 60.0, 'hi': 80.0}, 'D', 'peak', win, series, 1.0)
    assert row['status'] == 'fail'
    assert row['reaches_it_on_day'] == 3.0 and row['late_by_days'] == 1.0
    assert 'the size is inside the interval' in row['why']


@needs_spec
def test_the_counted_and_recorded_tiers_are_summed_apart(tmp_runs):
    """Six of the nine cards stand for a hole in the treatment side and the expectation
    file says to record them apart. One total over all nine would either fail the
    requirement for a hole already known, or hide it."""
    from vh_core import judge_d
    rows = [{'card': 'D01', 'counts_toward_pass': True, 'status': 'fail',
             'counts': {'pass': 4, 'fail': 9, 'marginal': 0, 'gap': 1, 'no_interval': 0}},
            {'card': 'D09', 'counts_toward_pass': False, 'status': 'fail',
             'counts': {'pass': 0, 'fail': 9, 'marginal': 0, 'gap': 5, 'no_interval': 0}}]
    out = judge_d.summarize(rows)
    assert out['tiers']['counted']['cards'] == ['D01']
    assert out['tiers']['recorded']['cards'] == ['D09']
    assert out['counts']['fail'] == 9, 'the requirement reads the counted tier only'


# -- the two-stage protocol -----------------------------------------------------

@needs_spec
def test_an_input_shape_is_a_step_a_ramp_or_something_to_solve_for(tmp_runs):
    from vh_core import disease
    assert disease.shape_of({'var': 'a', 'dose': 3.0})['kind'] == 'step'
    assert disease.shape_of({'var': 'a', 'dose': 3.0, 'ramp': True})['kind'] == 'ramp'
    t = {'var': 'bmi', 'value': 33.0, 'by_day': 730, 'then': 'hold'}
    assert disease.shape_of({'var': 'a', 'dose': None, 'target': t})['kind'] == 'solve'
    assert disease.shape_of({'var': 'a', 'dose': None})['kind'] == 'unreadable'


@needs_spec
def test_a_ramp_is_a_staircase_that_starts_at_the_reference_value(tmp_runs):
    """The engine holds an input at a level over a date range, so a linear ramp is cut
    into treads. Each tread sits at the ramp's value in its middle, so the staircase has
    the area of the ramp it stands for."""
    from vh_core import disease
    segs = disease._staircase(3.4, 8.0, 7300)
    assert len(segs) == disease.RAMP_SEGMENTS
    assert segs[0][0] == 1 and segs[-1][1] == 7300
    assert 3.4 < segs[0][2] < 3.45, 'it starts just above the reference value'
    assert 7.95 < segs[-1][2] <= 8.0, 'and arrives at the dose'
    mid = segs[len(segs) // 2][2]
    assert abs(mid - 5.7) < 0.1, 'and is linear in between'
    assert all(a[1] < b[0] for a, b in zip(segs, segs[1:])), 'the treads do not overlap'


@needs_spec
def test_a_ramped_input_still_gets_a_stepped_arm_of_its_own(tmp_runs):
    """The cards ask for the step version to be run as well, as a time-constant check,
    while the course itself is the joint arm. The stepped copy needs the dose as its
    level: taking the ramp's target without it raised a KeyError instead."""
    from vh_core import disease, judge as vh_judge
    card = {c['id']: c for c in vh_judge.load_spec('d')}['D05']
    a = disease.arms(card)
    sodium = a['meta']['sodium_g@0']['shapes']['sodium_g']
    assert sodium['kind'] == 'step' and sodium['value'] == 8.0
    assert a['main'] == 'joint', 'the course is the joint arm'
    assert a['meta']['joint']['shapes']['sodium_g']['kind'] == 'ramp'
    assert a['meta']['joint']['solves'] == ['energy_intake']


@needs_spec
def test_the_bracket_is_searched_on_both_sides_of_the_reference_value(tmp_runs):
    """On the hypertension card the other risk factors carry the body past the weight it
    asks for, so reaching that target needs less intake than the reference, not more.
    Searching upward only sent the intake to 1.3 million kcal before giving up."""
    from vh_core import disease
    assert disease.BRACKET_MAX > 0
    src = __import__('inspect').getsource(disease.solve_target)
    assert 'v_ref < tval' in src and 'lo / 2.0' in src, 'both directions'


@needs_spec
def test_a_solved_target_is_reached_and_recorded(tmp_runs):
    """A target the card states as a body state, solved for rather than dosed."""
    from vh_core import disease, judge as vh_judge, judge_d, runs as vh_runs
    card = {c['id']: c for c in vh_judge.load_spec('d')}['D07']
    run = disease.run_card(card, root=tmp_runs, days=800)
    assert run['executable'], run.get('why')
    sol = run['identity']['disease']['solutions']['energy_intake']
    assert sol['solved'] and sol['target']['var'] == 'bmi'
    assert abs(sol['reached'] - 33.5) <= disease.TARGET_REL_TOL * 33.5
    assert sol['first'] > sol['reference_value'], 'it takes more than the reference intake'
    series = vh_runs.series(run['run_id'], root=tmp_runs)
    v = judge_d.judge_card(card, run, series)
    assert any('was solved for, not dosed' in n for n in v['notes'])


@needs_spec
def test_a_maintenance_level_that_did_not_converge_is_said_so(tmp_runs):
    """A chronic phase is read off a body held at a target, so a hold that did not hold
    is reading the input as well as the illness, and must not pass for one that held."""
    from vh_core import judge_d
    run = {'run_id': 'x', 'identity': {'disease': {
        'main': 'joint', 'solutions': {'energy_intake': {
            'target': {'var': 'bmi', 'value': 33.0}, 'first': 2997.0, 'reached': 33.0,
            'by_day': 730, 'maintenance': 2802.0, 'maintenance_solved': False,
            'maintenance_why': 'the iteration did not reach 5 kcal a day',
            'weight_drift_kg': 10.5}}}}}
    v = judge_d.judge_card({'id': 'D06', 'phases': []}, run, {'joint': {}, 'ref': {}})
    assert any(n.startswith('WARNING') and 'did not converge' in n for n in v['notes'])
    assert any('10.5' in n or '+10.50' in n for n in v['notes']), 'the drift is named'


@needs_spec
def test_an_input_with_no_dose_does_not_stop_the_card_but_is_named(tmp_runs):
    """The pneumonia card stacks on cigarettes and names no amount. Refusing the whole
    card would throw away what the rest of the protocol does show; running it silently
    would attribute to pneumonia what was never raised."""
    from vh_core import disease, judge as vh_judge, judge_d, runs as vh_runs
    card = {c['id']: c for c in vh_judge.load_spec('d')}['D02']
    run = disease.run_card(card, root=tmp_runs, days=20)
    assert run['executable'], run.get('why')
    assert [u['var'] for u in run['identity']['disease']['not_applied']] == ['smoking_cigs']
    series = vh_runs.series(run['run_id'], root=tmp_runs)
    v = judge_d.judge_card(card, run, series)
    assert any('not applied in full' in n and 'smoking_cigs' in n for n in v['notes'])


@needs_spec
def test_a_phase_the_body_never_reaches_is_not_a_pass(tmp_runs):
    """The kidney card asks the body through three stages of falling filtration and over
    thirty years of held obesity it reaches the first. Counting only the cells reported
    that card as passing, on the two cells of the one phase that happened — the "unjudged
    therefore fine" answer again. A phase dated by a state and never reached is a failure
    of the body, while a phase the expectation file dates by nothing is not."""
    from vh_core import judge_d
    card = {'id': 'D06', 'counts_toward_pass': False, 'protocol': 'two_stage', 'phases': [
        {'name': 'onset', 'day': None, 'dated_by': 'gfr',
         'expect': [{'var': 'gfr', 'lo': 60.0, 'hi': 89.0}]},
        {'name': 'peak', 'day': None, 'dated_by': 'gfr',
         'expect': [{'var': 'gfr', 'lo': 15.0, 'hi': 29.0}]},
        {'name': 'resolution', 'day': None, 'expect': [{'var': 'gfr', 'note': 'prose'}]}]}
    run = {'run_id': 'x', 'identity': {'disease': {'main': 'joint'}}}
    series = {'joint': {'gfr': [100.0, 95.0, 80.0]}, 'ref': {'gfr': [100.0] * 3}}
    v = judge_d.judge_card(card, run, series)
    assert v['counts']['pass'] == 1 and v['counts']['fail'] == 0
    assert v['phases_never_reached'] == ['peak'], 'dated by a state, never reached'
    assert v['status'] == 'fail', 'a card is not passed on the one phase that happened'
    out = judge_d.summarize([v])
    assert out['tiers']['recorded']['phases_never_reached'] == {'D06': ['peak']}


# -- the page -------------------------------------------------------------------

def _page():
    import pathlib
    return pathlib.Path(__file__).resolve().parents[2] / 'plugins/virtual_human/dist/index.html'


def test_the_page_is_a_bundle_and_calls_only_endpoints_that_exist():
    """The page and the backend are two shells over one core, so a page that calls an
    endpoint the backend does not have is a broken shell, and silently: the fetch 404s
    and the panel stays empty."""
    import pathlib
    import re

    import yaml
    root = pathlib.Path(__file__).resolve().parents[2] / 'plugins/virtual_human'
    manifest = yaml.safe_load((root / 'manifest.yaml').read_text(encoding='utf-8'))
    assert manifest['ui']['type'] == 'bundle'
    entry = root / manifest['ui']['root'] / manifest['ui']['entry']
    assert entry.is_file(), 'the manifest names a page that is there'
    html = entry.read_text(encoding='utf-8')
    called = set(re.findall(r"api\('([a-z_]+)'", html))
    have = set(re.findall(r'def endpoint_([a-z_]+)\(',
                          (root / 'backend.py').read_text(encoding='utf-8')))
    assert called, 'the page talks to its backend'
    assert called <= have, f'the page calls endpoints that do not exist: {sorted(called - have)}'


def test_the_page_refers_to_no_element_it_does_not_contain():
    import re
    html = _page().read_text(encoding='utf-8')
    ids = set(re.findall(r'id="([^"]+)"', html))
    used = set(re.findall(r"\$\('([^']+)'\)", html))
    assert used, 'the script reaches for elements'
    assert used <= ids, f'the script reaches for elements the page lacks: {sorted(used - ids)}'


def test_the_page_loads_nothing_from_the_internet():
    """A plugin page must work offline, so everything it needs is inside dist/."""
    import re
    html = _page().read_text(encoding='utf-8')
    external = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    assert not external, f'the page loads from outside: {external}'
    assert 'data-theme' in html, 'and it follows the dark and light themes of the host'


@needs_spec
def test_status_answers_for_all_three_requirements_at_once(tmp_runs, monkeypatch):
    """One place, one answer, which ADR 0187 says the question has never had — and with
    it the two things that answer is worthless without: whether the three verdicts were
    made against the same body, and whether any of them is a partial run. It lives in the
    core because both shells ask it; a copy in the page would be a second answer."""
    monkeypatch.setenv('VH_RUNS_PATH', str(tmp_runs))
    from vh_core import status as vh_status
    out = vh_status.current('male')
    assert [r['requirement'] for r in out['requirements']] == ['R1', 'R2', 'R3']
    assert all(r['status'] == 'not run' for r in out['requirements']), 'nothing has been run'
    assert out['coherent'] is True and out['why_not_coherent'] is None
    assert vh_status.WHOLE == {'S': 29, 'D': 9}, 'what a whole verdict of each group covers'


def _backend_module():
    """Load the plugin backend under a name of its own.

    Several plugins have a backend.py, so a plain `import backend` picks whichever one
    got there first and the test passes or fails by import order.
    """
    import importlib.util
    import pathlib
    p = pathlib.Path(__file__).resolve().parents[2] / 'plugins/virtual_human/backend.py'
    spec = importlib.util.spec_from_file_location('vh_backend_under_test', p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_verdict_says_which_body_it_was_made_against():
    """The manifest carries the commits, but the verdict is the file that gets copied
    into the project's home and read on another machine, where the manifest is not. The
    S and D verdicts were written without them for three versions: `status` looked right
    only because it reads the manifest, and the copy in the home could not say what it
    was a verdict about (ADR 0187 point 22)."""
    stamp = _backend_module()._stamp
    ident = {'engine_commit': 'abc1234', 'models_commit': 'def5678', 'vh_core': '0.5.0',
             'kind': 's_group'}
    out = stamp({'counts': {'pass': 1}}, ident, 's_group_male_2026-01-01_aaaaaaaa')
    assert out['engine_commit'] == 'abc1234' and out['models_commit'] == 'def5678'
    assert out['vh_core'] == '0.5.0'
    assert out['verdict_id'] == 's_group_male_2026-01-01_aaaaaaaa', 'and it names itself'
    assert out['counts'] == {'pass': 1}, 'without disturbing the verdict itself'


def test_a_verdict_is_not_stamped_with_a_commit_nobody_knows():
    """Outside a checkout there is no commit to record, and `null` written into the
    field would read as a verdict that names its body and names it as nothing."""
    out = _backend_module()._stamp({}, {'engine_commit': None, 'models_commit': None},
                                   'd_group_male_2026-01-01_bbbbbbbb')
    assert 'engine_commit' not in out and 'models_commit' not in out
    assert out['verdict_id'] == 'd_group_male_2026-01-01_bbbbbbbb'


def _s_verdict(**over):
    """The shape judge_s.summarize returns, cut down to what the report reads."""
    return {'group': 'S', 'sex': 'male', 'counts': {'pass': 26, 'fail': 3, 'gap': 0},
            'cells': {'pass': 77, 'fail': 29, 'gap': 2, 'no_bound': 3},
            'checks': [], 'dead_inputs': [], 'reversals': [], 'skipped': [],
            'uncoupled': [],
            'dead_readouts': {'n_dead': 0, 'dead': [], 'judged': True,
                              'n_readouts': 143, 'inputs_swept': 29, 'threshold': 6},
            **over}


def _d_verdict(**over):
    tier = {'n_cards': 3, 'counts': {'pass': 20, 'fail': 12, 'marginal': 0, 'gap': 7,
                                    'no_interval': 0},
            'judged': 32, 'cards_failing': ['D01'], 'phases_never_reached': {},
            'cards_not_run': [], 'cards': ['D01', 'D03', 'D08']}
    return {'group': 'D', 'sex': 'male', 'status': 'fail', 'n': 9, 'judged': 32,
            'counts': tier['counts'], 'cards': [], 'skipped': [],
            'tiers': {'counted': tier, 'recorded': dict(tier, cards_failing=[])}, **over}


def test_the_readable_verdict_of_every_group_says_which_body_it_is_about():
    """The json is for agents and the markdown is for people, and the markdown is what
    gets read in the project's home. The S and D markdown had no such line at all."""
    human = _backend_module()._human
    body = {'engine_commit': 'abc1234', 'models_commit': 'def5678', 'vh_core': '0.5.0'}
    for name, o in (('S', _s_verdict(**body)), ('D', _d_verdict(**body))):
        text = human(o)
        assert 'engine abc1234' in text, f'the {name} verdict does not name its engine'
        assert 'model library def5678' in text, f'the {name} verdict names no library'
        assert 'vh_core 0.5.0' in text


def test_a_verdict_made_outside_a_checkout_claims_no_commit():
    """Rather than printing the word None where a commit belongs."""
    text = _backend_module()._human(_s_verdict())
    assert 'engine' not in text.split('\n')[0]
    assert 'None' not in text
