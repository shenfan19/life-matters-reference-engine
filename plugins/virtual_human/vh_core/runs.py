"""A run: one simulation of one body, landing as a directory with an id (ADR 0187).

The manifest is in two halves, and the split is the whole point of the design.

`identity` is everything that decides the numbers: the preset, the components and
their sha256, the inputs, the step and the days, the engine and library commits.
`run_id` is the hash of that half, so two runs with the same id had the same body
and the same inputs and their numbers may be compared directly, while two runs
with different ids are read manifest-first.

`provenance` is when it ran and how long it took. It is recorded and deliberately
kept out of the hash: a rerun that changes nothing keeps its id.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import pathlib
import subprocess

VH_CORE_VERSION = '0.5.0'


def runs_root() -> pathlib.Path:
    """Where runs land. The engine's output tree, beside the other CLI output."""
    p = os.environ.get('VH_RUNS_PATH')
    if p:
        return pathlib.Path(p)
    from . import assembly
    return assembly.ENGINE_ROOT / 'output' / 'vh_runs'


def _commit(repo: pathlib.Path) -> str | None:
    try:
        out = subprocess.run(['git', '-C', str(repo), 'rev-parse', '--short', 'HEAD'],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None
    except Exception:
        return None


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def make_identity(preset: dict, systems, component_files: dict, plans, days: int,
                  step_days: float, readout_day: int, people) -> dict:
    from . import assembly
    return {
        'preset': preset.get('id'),
        'systems': list(systems),
        'components': dict(sorted(component_files.items())),
        'plans': plans,
        'people': people or [],
        'days': days,
        'step_days': step_days,
        'readout_day': readout_day,
        'engine_commit': _commit(assembly.ENGINE_ROOT),
        'models_commit': _commit(assembly._models_dir().parent),
        'vh_core': VH_CORE_VERSION,
    }


def run_id(identity: dict, when: _dt.date | None = None) -> str:
    h = hashlib.sha256(_canonical(identity).encode('utf-8')).hexdigest()[:8]
    day = (when or _dt.date.today()).isoformat()
    return f"{identity.get('preset') or 'adhoc'}_{day}_{h}"


def as_plans(series: dict) -> dict:
    """Accept either {plan: {var: col}} or {var: col}, and return the former."""
    if series and all(isinstance(v, dict) for v in series.values()):
        return series
    return {'main': series}


def write(rid: str, identity: dict, provenance: dict, series: dict, panel: dict,
          root: pathlib.Path | None = None) -> pathlib.Path:
    """Write manifest.json, readouts.csv and panel.json of one run.

    A run holds one plan or many: the sensitivity of one input over a dozen
    amplitudes, or the natural course and the withdrawal of one illness, are one
    run with that many plans, judged together. `series` is keyed by plan, and a
    single-plan run may leave the key out.
    """
    d = (root or runs_root()) / rid
    d.mkdir(parents=True, exist_ok=True)
    (d / 'manifest.json').write_text(json.dumps(
        {'run_id': rid, 'identity': identity, 'provenance': provenance},
        ensure_ascii=False, indent=1), encoding='utf-8')
    step = identity.get('step_days') or 1.0
    with open(d / 'readouts.csv', 'w', encoding='utf-8') as f:
        f.write('plan,day,var,value\n')
        for plan, cols in as_plans(series).items():
            n = len(next(iter(cols.values()))) if cols else 0
            for v in sorted(cols):
                col = cols[v]
                for i in range(n):
                    f.write(f'{plan},{(i + 1) * step:g},{v},{float(col[i])!r}\n')
    (d / 'panel.json').write_text(json.dumps(panel, ensure_ascii=False, indent=1), encoding='utf-8')
    return d


def read(rid: str, root: pathlib.Path | None = None) -> dict:
    d = (root or runs_root()) / rid
    if not (d / 'manifest.json').is_file():
        raise RuntimeError(f'no such run: {rid}')
    out = {'dir': str(d), **json.loads((d / 'manifest.json').read_text(encoding='utf-8'))}
    for name, key in (('panel.json', 'panel'), ('verdict.json', 'verdict')):
        f = d / name
        if f.is_file():
            out[key] = json.loads(f.read_text(encoding='utf-8'))
    return out


def series(rid: str, vars_=None, plan: str | None = None,
           root: pathlib.Path | None = None) -> dict:
    """The readout table of a run.

    With `plan`, {var: [values]} of that plan; without it, {plan: {var: [values]}}.
    `vars_` keeps only some variables.
    """
    d = (root or runs_root()) / rid
    want = set(vars_) if vars_ else None
    out: dict = {}
    with open(d / 'readouts.csv', encoding='utf-8') as f:
        next(f)
        for line in f:
            pl, day, var, value = line.rstrip('\n').split(',', 3)
            if want and var not in want:
                continue
            if plan and pl != plan:
                continue
            out.setdefault(pl, {}).setdefault(var, []).append(float(value))
    return out.get(plan, {}) if plan else out


def listing(root: pathlib.Path | None = None) -> list:
    r = root or runs_root()
    if not r.is_dir():
        return []
    out = []
    for d in sorted(r.iterdir()):
        f = d / 'manifest.json'
        if not f.is_file():
            continue
        m = json.loads(f.read_text(encoding='utf-8'))
        i, p = m.get('identity', {}), m.get('provenance', {})
        out.append({'run_id': m.get('run_id', d.name), 'preset': i.get('preset'),
                    # Three kinds of thing land here: a course of one body, and the S
                    # and D verdicts, which are about a set of runs rather than one.
                    'kind': i.get('kind') or ('disease' if i.get('disease') else
                                              'sweep' if i.get('sweep') else 'run'),
                    'sex': (i.get('sex') or (i.get('disease') or {}).get('sex')
                            or (i.get('sweep') or {}).get('sex')),
                    'systems': len(i.get('systems') or []), 'days': i.get('days'),
                    'engine_commit': i.get('engine_commit'), 'models_commit': i.get('models_commit'),
                    'started_at': p.get('started_at'), 'duration_s': p.get('duration_s'),
                    'judged': (d / 'verdict.json').is_file()})
    return out
