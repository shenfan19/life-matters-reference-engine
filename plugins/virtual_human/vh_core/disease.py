"""Bringing the body to a disease state, as one run per card (ADR 0186 point 11).

The D group asks what illness looks like, so its unit of work is a course: an input
held at a clinical dose for a while, the body watched through the phases of the
disease, and then — where the card asks for it — the input withdrawn and the body
watched again. That is one run holding one plan per dose arm plus, where the card
names several inputs that go together, one arm that applies them at once.

What a card can and cannot say in a form code can follow:

  `sustained` is executable. The dose is the value the input is held at, not an
  increment: a card that says `water_safety: 0.1` means the input sits at 0.1 while
  everything else stays at its reference value.

  Taking a dose away has to be written down. A plan segment that ends does not put
  its input back: the engine holds the last level it was given, so a card whose
  exposure runs for five days went on being exposed for the rest of the run, and the
  acute infection card was judged for not clearing an infection it was still being
  given. Every arm now ends with a segment that puts the input back at the body's
  own reference value, which is what withdrawal means.

  `two_stage` is not, yet. Its target is written in prose — "raised until BMI 33,
  reached in the second year, then held" — and a target no code can read is a
  protocol no code can run. Those cards report that, rather than running something
  else and calling it the card.
"""
from __future__ import annotations

import datetime as _dt
import pathlib
import time

from . import assembly, runs, simulate

PLAN_REF = 'ref'
#: How long the body is watched after the perturbation is taken away, when the card
#: gives a withdrawal day. The cards state the recovery time in prose — "back to
#: baseline within 12 months", "24 to 48 h" — so the code gives it a year, which is
#: longer than every recovery any card describes, and reports when each readout
#: actually came back rather than asserting a deadline the card did not write.
WITHDRAWAL_DAYS = 365
#: The horizon of a card whose phases are defined by a readout or a dose rather than
#: by a day. Such a card dates its phases by where a readout is, so the horizon only
#: has to be long enough for the readout to get there, and getting there can take
#: decades: the kidney card's stages are filtration rates and the filtration rate falls
#: 3 to 5 mL/min a year, so reaching its G4 stage from the reference 103 takes over
#: twenty years. Five years, the first value here, made the card report that the body
#: cannot reach a stage it simply had not reached yet. Thirty years is the span of the
#: natural history these chronic cards describe.
DEFAULT_DAYS = 10950


#: The most segments a ramp is cut into. The engine holds an input at a level over a
#: date range, so a linear ramp is a staircase; 120 steps puts a twenty-year ramp on a
#: two-month tread, well inside the fourteen-day time constant of the readout the
#: hypertension card is about.
RAMP_SEGMENTS = 120


def shape_of(row: dict) -> dict:
    """How one input of a card moves: a step, a ramp, or something to be solved for.

    A dose is a level the input is held at. `ramp: true` means it walks there from the
    body's own reference value over the input's own `days` — the chronic cards insist on
    that, because their phase dates are the natural history of risk factors accumulating
    and a step input would measure nothing but the readout's time constant. A `target`
    means the card states where the body should end up instead of what to feed it, and
    the level is found by solving.
    """
    var, dose, target = row.get('var'), row.get('dose'), row.get('target')
    if isinstance(target, dict) and target.get('var'):
        return {'kind': 'solve', 'var': var, 'target': dict(target),
                'days': row.get('days'), 'label': row.get('label')}
    if dose is None:
        return {'kind': 'unreadable', 'var': var, 'label': row.get('label'),
                'why': 'the card gives neither a dose nor a target'}
    if row.get('ramp'):
        return {'kind': 'ramp', 'var': var, 'to': float(dose), 'days': row.get('days'),
                'label': row.get('label')}
    return {'kind': 'step', 'var': var, 'value': float(dose), 'days': row.get('days'),
            'label': row.get('label')}


def segments(shape: dict, ref: float, days: int, wday: int | None,
             solved: dict | None = None) -> list:
    """The plan segments one input's shape comes to, withdrawal included.

    Withdrawal is written down rather than left to the end of a segment, because a
    segment that runs out leaves the engine holding the last level it was given.
    """
    last = int(shape['days']) if shape.get('days') else (wday or days)
    last = min(last, days)
    segs = []
    if shape['kind'] == 'step':
        segs = [(1, last, float(shape['value']))]
    elif shape['kind'] == 'ramp':
        segs = _staircase(ref, float(shape['to']), last)
    elif shape['kind'] == 'solve':
        t = shape['target']
        by = min(int(t.get('by_day') or last), days)
        x = float((solved or {}).get('first'))
        if (t.get('then') or 'hold') == 'ramp':
            segs = _staircase(ref, x, by)
        else:
            segs = [(1, by, x)]
        m = (solved or {}).get('maintenance')
        if m is not None and by < last:
            segs.append((by + 1, last, float(m)))
            last = last                                  # the maintenance runs to `last`
    if last < days:
        segs.append((last + 1, days, float(ref)))
    return segs


def _staircase(start: float, end: float, over_days: int) -> list:
    """A linear ramp as the levels the engine can actually hold."""
    n = max(1, min(RAMP_SEGMENTS, int(over_days)))
    width = over_days / n
    out = []
    for k in range(n):
        d0 = int(round(k * width)) + 1
        d1 = int(round((k + 1) * width))
        if d1 < d0:
            continue
        # The level of a tread is the ramp at its middle, so the staircase has the
        # same area under it as the ramp it stands for.
        frac = (k + 0.5) / n
        out.append((d0, min(d1, over_days), start + (end - start) * frac))
    return out


def arms(card: dict) -> dict:
    """The dose arms of one card: which are executable, and which plan is the main one.

    An input appears once per clinical severity, so several entries naming the same
    variable are that input's arms, and entries naming different variables are
    separate paths — except when each names a different variable and gives exactly
    one dose, which is a card asking for them together: D09 wants unsafe water and
    too little of it at the same time, and either alone is not the card.

    A chronic card is always of that second kind, and its joint arm is the one that
    carries the protocol in full — the ramps ramped and the targets solved for. The
    single-input arms stay stepped, which is what the cards ask for when they say the
    step version is still to be run but belongs to the time-constant checks rather
    than to the course.
    """
    rows = [r for r in (card.get('inputs') or []) if r.get('var')]
    by_var: dict = {}
    unreadable = []
    for r in rows:
        sh = shape_of(r)
        if sh['kind'] == 'unreadable':
            unreadable.append(sh)
            continue
        by_var.setdefault(sh['var'], []).append(sh)

    plans, meta = [], {}
    for var, shapes in by_var.items():
        for i, sh in enumerate(shapes):
            if sh['kind'] == 'solve':
                # A solved input has no level of its own to step to, so it gets no
                # single-input arm; it exists only inside the joint protocol.
                continue
            pid = f'{var}@{i}'
            plans.append(pid)
            stepped = (dict(sh, kind='step', value=sh['to']) if sh['kind'] == 'ramp' else sh)
            meta[pid] = {'shapes': {var: stepped},
                         'days': sh.get('days'), 'label': sh.get('label'),
                         'arm': var, 'index': i,
                         'note': ('stepped, for the time-constant checks; the course itself is '
                                  'the joint arm') if sh['kind'] == 'ramp' else None}
    joint = None
    if not unreadable and len(by_var) > 1 and all(len(v) == 1 for v in by_var.values()):
        joint = 'joint'
        shapes = {v: sh[0] for v, sh in by_var.items()}
        plans.append(joint)
        meta[joint] = {'shapes': shapes,
                       'days': next((sh.get('days') for sh in shapes.values() if sh.get('days')), None),
                       'label': 'every input of the card at once, the protocol in full',
                       'arm': 'joint', 'index': 0,
                       'solves': [sh['var'] for sh in shapes.values() if sh['kind'] == 'solve']}
    main = joint or (plans[0] if plans else None)
    return {'plans': plans, 'meta': meta, 'main': main, 'unreadable': unreadable,
            'n_inputs': len(rows)}


#: The bisection stops when the target readout is this close, relatively, to the value
#: the card names. A tenth of a percent of a BMI of 33 is 0.03, far below anything the
#: card's own intervals distinguish.
TARGET_REL_TOL = 0.001
BISECT_MAX = 24
#: How many times the bracket may double or halve away from the reference value.
BRACKET_MAX = 8
#: Energy to body mass, for reporting a drift in the units the cards use.
KCAL_PER_KG = 7700.0
#: The maintenance intake is converged when the body is energy neutral, which is the
#: rule ADR 0186 point 8 already states for the whole project: under 5 kcal a day.
NEUTRAL_KCAL = 5.0
NEWTON_MAX = 20
#: The most one secant step may move the intake, as a fraction of it. A measured slope
#: can be wrong where the body answers non-linearly, and an undamped step then throws
#: the intake somewhere absurd and the next slope with it.
NEWTON_DAMPING = 0.33


def _probe_body(systems, step_days: float, root: pathlib.Path):
    return assembly.assemble(systems, [{'id': PLAN_REF, 'segs': {}}], 1, step_days,
                             scenario_path=root / '_probe' / 'scenario.yaml', name='probe')


def _trial(systems, segs: dict, days: int, step_days: float, sex: str,
           root: pathlib.Path, want: tuple):
    """Run one candidate protocol and read the variables the solver needs. No run is
    written: a trial is not an answer and must not land in the run directory."""
    plans = [{'id': 'try', 'segs': segs}]
    body = assembly.assemble(systems, plans, days, step_days,
                             scenario_path=root / '_solve' / 'scenario.yaml', name='solve')
    initial = assembly.reference_individual(sex)
    out = body.advance('try', days=days, step_days=step_days, initial=initial or None)
    cols = runs.as_plans({'try': out}).get('try', out)
    return {v: cols[v] for v in want if v in cols}


def solve_target(shape: dict, others: dict, refs: dict, systems, days: int,
                 step_days: float, sex: str, root: pathlib.Path,
                 wday: int | None) -> dict:
    """Find the intake a card asks for by naming where the body should end up.

    Two stages, which is what `two_stage` means and why the cards call it that.

    First a bisection on the level that brings the target readout to the value the card
    names on the day it names. The search is bracketed by the reference value below and
    by doubling above until the target is overshot, so the bracket is found rather than
    assumed; a target the input cannot reach at any level is reported as unreachable,
    with the best the search managed, instead of silently returning the top of the
    bracket.

    Then, for a target the card says to hold, a secant iteration on the maintenance
    level. Subtracting the mean energy balance from the intake — exact in the units
    involved, the balance being kcal a day — is only the first step, because the body
    answers a smaller intake by losing mass and a lighter body spends less, so the
    balance moves by about a fourteenth of what the intake does. Over the kidney card's
    thirty years that negative feedback left the iteration crawling: twelve steps took
    the balance from 25 to 11 kcal a day and the body still drifted 10 kg. From the
    second step the slope is measured from the last two tries and the step is the one
    that slope says will reach zero, damped so a single step cannot move the intake by
    more than a third. It converges when the body is energy neutral by the rule of ADR
    0186 point 8, under 5 kcal a day; the mass drift is reported beside it, and a
    maintenance level that did not converge is reported as such and not passed off as
    one that did. Without this second
    stage a chronic card has no steady state: the default system set carries no appetite
    component, so a sustained surplus grows the body without bound and the phases would
    be reading the input rather than the illness.
    """
    t = shape['target']
    tvar, tval = t['var'], float(t['value'])
    by = min(int(t.get('by_day') or days), days)
    then = (t.get('then') or 'hold').strip()
    var = shape['var']
    ref = float(refs[var])
    want = (tvar, 'energy_balance_ma', 'body_weight')
    trace = []

    def at(x: float, upto: int):
        segs = dict(others)
        sh = dict(shape, kind='ramp', to=x, days=by) if then == 'ramp' else \
            {'kind': 'step', 'var': var, 'value': x, 'days': by}
        segs[var] = segments(sh, ref, upto, None)
        got = _trial(systems, segs, upto, step_days, sex, root, want)
        col = got.get(tvar)
        if col is None:
            raise RuntimeError(f'the body has no readout {tvar}, so this target cannot be solved for')
        i = max(0, min(int(round(by / step_days)) - 1, len(col) - 1))
        return float(col[i]), got

    # The bracket is searched on both sides of the reference value. Going up only
    # assumes the target lies above where the body already is, and on the hypertension
    # card it does not: stopping exercise and the other risk factors ramping by
    # themselves carry the body past the 91.3 kg the card asks for, so reaching that
    # target needs *less* intake than the reference, not more. Searching one way sent
    # the intake to 1.3 million kcal before giving up.
    v_ref, _ = at(ref, by)
    if abs(v_ref - tval) <= TARGET_REL_TOL * abs(tval):
        lo = hi = ref
        v_lo = v_hi = v_ref
    elif v_ref < tval:
        lo, v_lo = ref, v_ref
        hi, v_hi, k = max(ref * 2.0, ref + 1.0), None, 0
        while k < BRACKET_MAX:
            v_hi, _ = at(hi, by)
            if v_hi >= tval:
                break
            lo, v_lo, hi, k = hi, v_hi, hi * 2.0, k + 1
    else:
        hi, v_hi = ref, v_ref
        lo, v_lo, k = ref / 2.0, None, 0
        while k < BRACKET_MAX:
            v_lo, _ = at(lo, by)
            if v_lo <= tval:
                break
            hi, v_hi, lo, k = lo, v_lo, lo / 2.0, k + 1
    if v_lo is None or v_hi is None or (v_hi - tval) * (v_lo - tval) > 0:
        return {'solved': False, 'var': var, 'target': t,
                'why': f'no level between {lo:g} and {hi:g} brings {tvar} to {tval:g} by day {by}; '
                       f'the search reached {v_lo:g} below and {v_hi:g} above',
                'searched': [lo, hi], 'reached': [v_lo, v_hi],
                'at_reference_value': v_ref}
    x = hi
    for _ in range(BISECT_MAX):
        x = 0.5 * (lo + hi)
        v, _ = at(x, by)
        trace.append({'x': x, tvar: v})
        if abs(v - tval) <= TARGET_REL_TOL * abs(tval):
            break
        if (v - tval) * (v_lo - tval) > 0:
            lo, v_lo = x, v
        else:
            hi, v_hi = x, v
    out = {'solved': True, 'var': var, 'target': t, 'first': x, 'reached': v,
           'by_day': by, 'then': then, 'bisection_steps': len(trace),
           'reference_value': ref}
    if then == 'ramp' or by >= days:
        return out

    # Stage two: the maintenance level, by Newton on the mass drift after `by_day`.
    m = x
    i0 = max(0, int(round(by / step_days)) - 1)
    for k in range(NEWTON_MAX):
        segs = dict(others)
        segs[var] = segments(dict(shape), ref, days, wday,
                             {'first': x, 'maintenance': m})
        got = _trial(systems, segs, days, step_days, sex, root, want)
        bal = got.get('energy_balance_ma')
        w = got.get('body_weight')
        if bal is None or w is None:
            out.update(maintenance=m, maintenance_solved=False,
                       maintenance_why='the body has no energy_balance_ma or body_weight readout')
            return out
        tail = [float(z) for z in bal[i0:]]
        mean_bal = sum(tail) / len(tail) if tail else 0.0
        drift = float(w[-1]) - float(w[i0])
        out['maintenance_trace'] = out.get('maintenance_trace', []) + [
            {'intake': m, 'energy_balance_ma': mean_bal, 'weight_drift_kg': drift}]
        if abs(mean_bal) < NEUTRAL_KCAL:
            out.update(maintenance=m, maintenance_solved=True, maintenance_steps=k + 1,
                       energy_balance_ma=mean_bal, weight_drift_kg=drift)
            return out
        prev = out['maintenance_trace'][-2] if len(out['maintenance_trace']) > 1 else None
        step = mean_bal
        if prev is not None and m != prev['intake']:
            slope = (mean_bal - prev['energy_balance_ma']) / (m - prev['intake'])
            if slope > 1e-6:
                step = mean_bal / slope
        cap = NEWTON_DAMPING * abs(m)
        m -= max(-cap, min(cap, step))
    out.update(maintenance=m, maintenance_solved=False, maintenance_steps=NEWTON_MAX,
               energy_balance_ma=mean_bal, weight_drift_kg=drift,
               maintenance_why=f'the Newton iteration did not reach {NEUTRAL_KCAL:g} kcal a day '
                               f'in {NEWTON_MAX} steps; it stands at {mean_bal:.3g}')
    return out


def horizon(card: dict) -> int:
    """How many days the course is run for, from what the card itself says."""
    end = 0
    for ph in (card.get('phases') or []):
        day = ph.get('day')
        if isinstance(day, dict) and day.get('hi') is not None:
            end = max(end, int(day['hi']))
    for r in (card.get('inputs') or []):
        if r.get('days'):
            end = max(end, int(r['days']))
    wd = (card.get('withdrawal') or {}).get('day')
    if isinstance(wd, (int, float)):
        end = max(end, int(wd))
    return (end or DEFAULT_DAYS) + (WITHDRAWAL_DAYS if withdrawal_day(card) else 0)


def withdrawal_day(card: dict) -> int | None:
    """The day the perturbation is taken away, when the card names one.

    A card may ask for withdrawal with `day: null`, meaning "after the course" rather
    than a date. Then the end of the described course is the withdrawal day, which is
    the only reading that does not invent a number.
    """
    w = card.get('withdrawal')
    if not isinstance(w, dict):
        return None
    if isinstance(w.get('day'), (int, float)):
        return int(w['day'])
    end = 0
    for ph in (card.get('phases') or []):
        day = ph.get('day')
        if isinstance(day, dict) and day.get('hi') is not None:
            end = max(end, int(day['hi']))
    for r in (card.get('inputs') or []):
        if r.get('days'):
            end = max(end, int(r['days']))
    return end or DEFAULT_DAYS


def systems_for_card(card: dict, base=None) -> tuple:
    """The components that read every input of this card, asked of the engine."""
    from . import sweep
    systems = tuple(base or assembly.BASE_SYSTEMS)
    for r in (card.get('inputs') or []):
        var = r.get('var')
        if not var:
            continue
        got = sweep.systems_for(var, base)
        systems = tuple(dict.fromkeys(systems + tuple(got)))
    return systems


def run_card(card: dict, sex: str = 'male', step_days: float = 1.0,
             days: int | None = None, root: pathlib.Path | None = None,
             reuse: bool = True, systems=None) -> dict:
    """Run one disease card. Returns the run, or says why the card cannot be run."""
    cid = card.get('id')
    protocol = (card.get('protocol') or '').strip()
    a = arms(card)
    if protocol not in ('sustained', 'two_stage'):
        return {'card': cid, 'executable': False, 'protocol': protocol,
                'why': f'this core does not know the protocol {protocol!r}', 'arms': a}
    # An input with neither a dose nor a target does not stop the card: the pneumonia
    # card asks for cigarettes "stacked on to raise airway inflammation" and names no
    # amount, and refusing the whole card for that would throw away what the rest of
    # the protocol does show. It is run without that input and the verdict says which
    # half of the protocol was not applied, the same as for a coupling stated in prose.
    if not a['plans']:
        return {'card': cid, 'executable': False, 'protocol': protocol,
                'why': 'no input of the card carries a dose or a target', 'arms': a}

    systems = systems_for_card(card, systems)
    days = int(days or horizon(card))
    wday = withdrawal_day(card)
    root = root or runs.runs_root()

    base = {'energy_intake': 2050.0} if sex == 'female' else {}
    plans = [{'id': PLAN_REF, 'segs': {k: [(1, days, float(v))] for k, v in base.items()}}]
    probe = _probe_body(systems, step_days, root)
    refs = {}
    for m in a['meta'].values():
        for var in m['shapes']:
            if var not in refs:
                refs[var] = float(probe.reference_input(var))

    # The joint arm carries the protocol in full, so a target in it is solved for
    # before any arm is written. Solving needs the other inputs already shaped, since
    # how much intake brings a body to a BMI depends on whether it is also exercising.
    solutions: dict = {}
    jm = a['meta'].get(a['main']) or {}
    for var, sh in (jm.get('shapes') or {}).items():
        if sh['kind'] != 'solve':
            continue
        others = {v: segments(o, refs[v], days, wday)
                  for v, o in jm['shapes'].items() if v != var and o['kind'] != 'solve'}
        others.update({k: [(1, days, float(v))] for k, v in base.items()})
        try:
            solutions[var] = solve_target(sh, others, refs, systems, days, step_days,
                                          sex, root, wday)
        except Exception as e:
            return {'card': cid, 'executable': False, 'protocol': protocol,
                    'why': f'the target of {var} could not be solved for: {e}', 'arms': a}
        if not solutions[var].get('solved'):
            return {'card': cid, 'executable': False, 'protocol': protocol,
                    'why': solutions[var]['why'], 'arms': a, 'solutions': solutions}

    for pid in a['plans']:
        m = a['meta'][pid]
        segs = {k: [(1, days, float(v))] for k, v in base.items()}
        for var, sh in m['shapes'].items():
            segs[var] = segments(sh, refs[var], days, wday, solutions.get(var))
        plans.append({'id': pid, 'segs': segs})

    preset = {'id': f'disease_{cid}', 'name': f"{cid} {card.get('name')}",
              'systems': systems, 'individual': {'sex': sex}, 'people': [],
              'schedule': {'days': days, 'step_days': step_days, 'readout_day': 90,
                           'inputs': {}}}
    digest = assembly.component_digest(systems)
    identity = runs.make_identity(preset, systems, digest,
                                  [{'id': q['id'], 'segs': {k: [list(s) for s in v]
                                                            for k, v in q['segs'].items()}} for q in plans],
                                  days, step_days, 90, [])
    identity['disease'] = {'card': cid, 'name': card.get('name'), 'protocol': protocol,
                           'sex': sex, 'arms': {p: a['meta'][p] for p in a['plans']},
                           'main': a['main'], 'withdrawal_day': wday,
                           'withdrawn_to': refs, 'solutions': solutions,
                           'not_applied': a['unreadable'],
                           'held_inputs': {k: float(v) for k, v in base.items()}}
    rid = runs.run_id(identity)
    if reuse and (root / rid / 'manifest.json').is_file():
        out = runs.read(rid, root)
        out.update(reused=True, executable=True, card=cid)
        return out

    t0 = time.time()
    started = _dt.datetime.now().astimezone().isoformat(timespec='seconds')
    body = assembly.assemble(systems, plans, days, step_days,
                             scenario_path=root / rid / 'scenario.yaml', name=preset['id'])
    initial = assembly.reference_individual(sex)
    series = {q['id']: body.advance(q['id'], days=days, step_days=step_days,
                                    initial=initial or None) for q in plans}
    panel = simulate.panel_of(series, 90, step_days)
    provenance = {'started_at': started, 'duration_s': round(time.time() - t0, 2),
                  'plans': sorted(series), 'n_states': len(next(iter(series.values()))),
                  'scenario': 'scenario.yaml', 'role': f'disease course of {cid}'}
    runs.write(rid, identity, provenance, series, panel, root)
    return {'dir': str(root / rid), 'run_id': rid, 'identity': identity, 'card': cid,
            'provenance': provenance, 'panel': panel, 'reused': False, 'executable': True}
