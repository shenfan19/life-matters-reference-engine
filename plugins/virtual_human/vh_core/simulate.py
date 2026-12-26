"""Running a preset and landing it as a run (ADR 0187 points 2 and 3).

Everything that produces numbers goes through here — the page, the command line and
the tests alike — so that there is exactly one kind of result, and anything looked
at on a page can be reproduced by a command.
"""
from __future__ import annotations

import datetime as _dt
import pathlib
import time

from . import assembly, presets, runs


def panel_of(series: dict, readout_day: int, step_days: float) -> dict:
    """The readouts at the panel day and at the end, plus the drift between them.

    Keyed by plan, like the series it reads.
    """
    out: dict = {}
    for plan, cols in runs.as_plans(series).items():
        if not cols:
            out[plan] = {}
            continue
        n = len(next(iter(cols.values())))
        i = max(0, min(int(round(readout_day / step_days)) - 1, n - 1))
        out[plan] = {v: {'start': float(col[0]), 'panel': float(col[i]), 'end': float(col[-1]),
                         'drift': float(col[-1] - col[i])} for v, col in cols.items()}
    return out


def run_reference(systems, days: int, step_days: float, sex: str = 'male',
                  readout_day: int = 90, root: pathlib.Path | None = None) -> dict:
    """The empty run a relative criterion is measured against.

    Several expectation cards are written as a drift from the reference value rather
    than as an absolute interval, and the reference value is the converged value of an
    empty run — same components, same days, same step — not the value a component
    declares. A declared value is where the body starts, not where it settles, and
    judging drift against it reports the settling as drift.
    """
    p = {'id': f'_ref_{sex}', 'name': f'reference baseline, {sex}',
         'systems': tuple(systems), 'individual': {'sex': sex}, 'people': [],
         'schedule': {'days': days, 'step_days': step_days, 'readout_day': readout_day,
                      'inputs': ({'energy_intake': 2050.0} if sex == 'female' else {})}}
    plans = presets.plans_of(p, days)
    digest = assembly.component_digest(p['systems'])
    identity = runs.make_identity(p, p['systems'], digest,
                                  [{'id': q['id'], 'segs': {k: [list(s) for s in v]
                                                            for k, v in q['segs'].items()}} for q in plans],
                                  days, step_days, readout_day, [])
    rid = runs.run_id(identity)
    root = root or runs.runs_root()
    if (root / rid / 'manifest.json').is_file():
        out = runs.read(rid, root)
        out['reused'] = True
        return out
    t0 = time.time()
    started = _dt.datetime.now().astimezone().isoformat(timespec='seconds')
    body = assembly.assemble(p['systems'], plans, days, step_days,
                             scenario_path=root / rid / 'scenario.yaml', name=p['id'])
    initial = assembly.reference_individual(sex)
    series = {q['id']: body.advance(q['id'], days=days, step_days=step_days,
                                    initial=initial or None) for q in plans}
    panel = panel_of(series, readout_day, step_days)
    provenance = {'started_at': started, 'duration_s': round(time.time() - t0, 2),
                  'plans': sorted(series), 'n_states': len(next(iter(series.values()))) if series else 0,
                  'scenario': 'scenario.yaml', 'role': 'reference baseline'}
    runs.write(rid, identity, provenance, series, panel, root)
    return {'dir': str(root / rid), 'run_id': rid, 'identity': identity,
            'provenance': provenance, 'panel': panel, 'reused': False}


def run_preset(name: str, days: int | None = None, step_days: float | None = None,
               root: pathlib.Path | None = None, reuse: bool = True) -> dict:
    """Run one preset and write the run. Returns the run's manifest and panel.

    With `reuse`, a run whose id already exists is not run again: the id is the hash
    of everything that decides the numbers, so an existing one holds the same answer.
    """
    p = presets.load(name)
    days = int(days or p['schedule']['days'])
    step_days = float(step_days or p['schedule']['step_days'])
    readout_day = int(p['schedule']['readout_day'])
    plans = presets.plans_of(p, days)
    people = p.get('people') or []

    digest = assembly.component_digest(p['systems'])
    identity = runs.make_identity(p, p['systems'], digest,
                                  [{'id': q['id'], 'segs': {k: [list(s) for s in v]
                                                            for k, v in q['segs'].items()}} for q in plans],
                                  days, step_days, readout_day, people)
    rid = runs.run_id(identity)
    root = root or runs.runs_root()
    if reuse and (root / rid / 'manifest.json').is_file():
        out = runs.read(rid, root)
        out['reused'] = True
        return out

    t0 = time.time()
    started = _dt.datetime.now().astimezone().isoformat(timespec='seconds')
    body = assembly.assemble(p['systems'], plans, days, step_days,
                             scenario_path=root / rid / 'scenario.yaml', name=p['id'])
    initial = assembly.reference_individual((p.get('individual') or {}).get('sex', 'male'))
    initial.update((p.get('individual') or {}).get('initial') or {})
    series = {q['id']: body.advance(q['id'], days=days, step_days=step_days,
                                    initial=initial or None) for q in plans}
    panel = panel_of(series, readout_day, step_days)
    provenance = {'started_at': started, 'duration_s': round(time.time() - t0, 2),
                  'plans': sorted(series), 'n_states': len(next(iter(series.values()))) if series else 0,
                  'scenario': 'scenario.yaml'}
    runs.write(rid, identity, provenance, series, panel, root)
    return {'dir': str(root / rid), 'run_id': rid, 'identity': identity,
            'provenance': provenance, 'panel': panel, 'reused': False}
