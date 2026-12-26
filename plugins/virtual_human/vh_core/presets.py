"""Presets: a body picked by name (ADR 0185 point 3, ADR 0187 point 5).

A preset says who the body is — which components, which reference individual, and
the template of the input schedule. It is a small YAML of its own and not a system
file of the game bridge, which says which models compose but carries neither the
reference individual nor the input schedule.

The initial values of a reference individual are part of the body, so they belong
to the model library, not here (ADR 0185 point 1). A preset names an individual;
`assembly.reference_individual` fetches the values from the library.
"""
from __future__ import annotations

import pathlib

import yaml

from . import assembly

PRESET_DIR = pathlib.Path(__file__).resolve().parent.parent / 'presets'


def _systems(spec) -> tuple:
    """`base`, `base+appetite`, `all`, or an explicit list."""
    if isinstance(spec, (list, tuple)):
        return tuple(spec)
    spec = (spec or 'base').strip()
    if spec == 'base':
        return assembly.BASE_SYSTEMS
    if spec == 'all':
        return assembly.BASE_SYSTEMS + assembly.OPTIONAL_SYSTEMS
    if spec.startswith('base+'):
        extra = tuple(s for s in spec[len('base+'):].split('+') if s)
        return assembly.BASE_SYSTEMS + extra
    raise RuntimeError(f'a preset cannot read the system set {spec!r}')


def load(name: str) -> dict:
    p = pathlib.Path(name)
    if not p.is_file():
        p = PRESET_DIR / f'{name}.yaml'
    if not p.is_file():
        raise RuntimeError(f'no such preset: {name}')
    d = yaml.safe_load(p.read_text(encoding='utf-8')) or {}
    d.setdefault('id', p.stem)
    d['systems'] = _systems(d.get('systems'))
    sch = d.setdefault('schedule', {})
    sch.setdefault('days', 365)
    sch.setdefault('step_days', 1.0)
    sch.setdefault('readout_day', 90)
    sch.setdefault('inputs', {})
    d.setdefault('individual', {})
    d.setdefault('people', [])
    d['_path'] = str(p)
    return d


def listing() -> list:
    out = []
    for f in sorted(PRESET_DIR.glob('*.yaml')):
        try:
            d = load(str(f))
        except Exception as e:                                    # a broken preset still shows
            out.append({'id': f.stem, 'error': str(e)})
            continue
        out.append({'id': d['id'], 'name': d.get('name'), 'systems': len(d['systems']),
                    'sex': (d.get('individual') or {}).get('sex', 'male'),
                    'days': d['schedule']['days'], 'step_days': d['schedule']['step_days'],
                    'readout_day': d['schedule']['readout_day'],
                    'inputs_set': sorted(d['schedule']['inputs']),
                    'people': len(d.get('people') or [])})
    return out


def plans_of(preset: dict, days: int | None = None) -> list:
    """Turn the input template of a preset into the plan the assembly wants.

    An input is written either as a constant for the whole run,

        inputs: {sodium_g: 9.0}

    or as segments, each `[day_from, day_to, value]`, for anything that starts,
    stops or changes partway:

        inputs: {pathogen_challenge: [[1, 5, 0.6]]}

    An input a preset does not name keeps its reference value, which is what makes
    every run a deviation from the reference state and nothing else.
    """
    days = days or preset['schedule']['days']
    segs: dict = {}
    for var, spec in (preset['schedule']['inputs'] or {}).items():
        if isinstance(spec, (int, float)):
            segs[var] = [(1, days, float(spec))]
        elif isinstance(spec, (list, tuple)):
            rows = []
            for s in spec:
                if not isinstance(s, (list, tuple)) or len(s) != 3:
                    raise RuntimeError(f'input {var}: a segment is [day_from, day_to, value], got {s!r}')
                rows.append((int(s[0]), int(s[1]), float(s[2])))
            segs[var] = rows
        else:
            raise RuntimeError(f'input {var}: a constant or a list of segments, got {spec!r}')
    return [{'id': 'main', 'segs': segs}]
