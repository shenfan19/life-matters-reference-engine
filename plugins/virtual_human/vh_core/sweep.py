"""Sweeping one input over its range, as one run with one plan per amplitude.

The S group asks what changing an input does, so its unit of work is not one
simulation but a dozen: the input walks from its reference value out to each end of
its declared range while every other input stays at its reference value. That is one
run holding that many plans (ADR 0187 point 3), which keeps a sweep reproducible by
id like any other run and comparable with the sweep of a later body.
"""
from __future__ import annotations

import datetime as _dt
import pathlib
import time

from . import assembly, runs, simulate

PLAN_REF = 'ref'

_CONSUMERS: dict = {}


def systems_for(var: str, base=None) -> tuple:
    """The smallest system set whose equations actually read this input.

    An input is declared in the input layer whether or not anything reads it, so a
    sweep over the base body alone would show the inputs of the optional components —
    disease, appetite — never moving anything, and that reads as a dead input when it
    is really an absent component. Asking the library which inputs a set is active in
    answers it without a hand-kept table.
    """
    base = tuple(base or assembly.BASE_SYSTEMS)
    key = (var, base)
    if key in _CONSUMERS:
        return _CONSUMERS[key]
    candidates = [base]
    for extra in assembly.OPTIONAL_SYSTEMS:
        candidates.append(base + (extra,))
    candidates.append(base + assembly.OPTIONAL_SYSTEMS)
    for cand in candidates:
        if var in set(assembly.active_inputs(cand)):
            _CONSUMERS[key] = cand
            return cand
    _CONSUMERS[key] = base
    return base


def levels(lo: float, hi: float, ref: float, per_side: int = 4) -> list:
    """The amplitudes to run: from the reference value out to each end, ends included.

    The reference value is always among them, because every readout of the S group is
    read as a change from it and a sweep that does not contain it has nothing to
    subtract.
    """
    lo, hi, ref = float(lo), float(hi), float(ref)
    ref = min(max(ref, lo), hi)
    out = {round(ref, 12)}
    for end in (lo, hi):
        if end == ref:
            continue
        for k in range(1, per_side + 1):
            out.add(round(ref + (end - ref) * k / per_side, 12))
    return sorted(out)


def sweep(var: str, lo: float, hi: float, systems=None, days: int = 365,
          step_days: float = 1.0, sex: str = 'male', per_side: int = 4,
          root: pathlib.Path | None = None, reuse: bool = True,
          extra_inputs: dict | None = None, label: str | None = None) -> dict:
    """Run one input over its range. Returns the run, with the amplitude of each plan."""
    systems = tuple(systems or assembly.BASE_SYSTEMS)
    root = root or runs.runs_root()

    # The reference value of the input is the body's, not the sweep's to choose.
    probe = assembly.assemble(systems, [{'id': PLAN_REF, 'segs': {}}], 1, step_days,
                              scenario_path=root / '_probe' / 'scenario.yaml', name='probe')
    ref = float(probe.reference_input(var))
    xs = levels(lo, hi, ref, per_side)

    base = dict(extra_inputs or {})
    if sex == 'female':
        base.setdefault('energy_intake', 2050.0)
    plans = [{'id': PLAN_REF, 'segs': {k: [(1, days, float(v))] for k, v in base.items()}}]
    amplitudes = {PLAN_REF: ref}
    for i, x in enumerate(xs):
        segs = {k: [(1, days, float(v))] for k, v in base.items()}
        segs[var] = [(1, days, float(x))]
        pid = f'x{i:02d}'
        plans.append({'id': pid, 'segs': segs})
        amplitudes[pid] = x

    preset = {'id': label or f'sweep_{var}', 'name': f'sweep of {var}',
              'systems': systems, 'individual': {'sex': sex}, 'people': [],
              'schedule': {'days': days, 'step_days': step_days, 'readout_day': 90,
                           'inputs': {}}}
    digest = assembly.component_digest(systems)
    identity = runs.make_identity(preset, systems, digest,
                                  [{'id': q['id'], 'segs': {k: [list(s) for s in v]
                                                            for k, v in q['segs'].items()}} for q in plans],
                                  days, step_days, 90, [])
    identity['sweep'] = {'input': var, 'reference': ref, 'amplitudes': amplitudes,
                         'range': [float(lo), float(hi)], 'sex': sex,
                         'held_inputs': {k: float(v) for k, v in base.items()}}
    rid = runs.run_id(identity)
    if reuse and (root / rid / 'manifest.json').is_file():
        out = runs.read(rid, root)
        out['reused'] = True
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
                  'scenario': 'scenario.yaml', 'role': f'sweep of {var}'}
    runs.write(rid, identity, provenance, series, panel, root)
    return {'dir': str(root / rid), 'run_id': rid, 'identity': identity,
            'provenance': provenance, 'panel': panel, 'reused': False}


def ordered(run: dict, at: str = 'panel') -> dict:
    """The sweep as {readout: [(amplitude, value), ...]} sorted by amplitude."""
    sw = (run.get('identity') or {}).get('sweep') or {}
    amps = sw.get('amplitudes') or {}
    panel = run.get('panel') or {}
    rows: dict = {}
    for pid, x in sorted(amps.items(), key=lambda kv: kv[1]):
        if pid == PLAN_REF:
            continue
        for v, d in (panel.get(pid) or {}).items():
            rows.setdefault(v, []).append((float(x), d.get(at)))
    return rows
