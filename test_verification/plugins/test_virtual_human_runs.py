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
