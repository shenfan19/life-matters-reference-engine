"""Evaluate the history layers of the model library for one place and year with the engine (ADR 0180).

The layers under models/history are LM format 1.1 files whose equations judge `lonlat` and `year`. The tools of this plugin
read them through the loader of the engine and evaluate them with one step of the engine, so a layer means the same in a
tool, in a run of the engine and in a game.
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
for p in (str(ROOT / 'reference_engine'), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.loader_engine import LoaderEngine  # noqa: E402
from src.paths import MODELS_DIR  # noqa: E402

LIBRARY = Path(os.environ.get('LM_MODELS_DIR') or MODELS_DIR).resolve()   # models/ of the library repository
REPO = LIBRARY.parent
LAYERS = LIBRARY / 'history'
GRID = REPO / 'models_bin' / 'grid'      # the grid with its catalogues and calibration

_loader = LoaderEngine(str(LIBRARY))


def rel(path):
    """The library path of a file, without .yaml, as imports and the loader name it."""
    return Path(path).resolve().relative_to(LIBRARY).with_suffix('').as_posix()


def load(path):
    """An LM file merged over its imports by the loader of the engine."""
    data = _loader.merged_data(rel(path))
    data.pop('_sources', None)
    return data


def values(doc):
    """The values the variables of a merged file declare."""
    return {k: v['value'] for k, v in (doc.get('variables') or {}).items() if isinstance(v, dict) and 'value' in v}


class Layers:
    """Some layers loaded once into one model of the engine, evaluated for a place and year as often as needed."""

    def __init__(self, paths, extra=None):
        self.paths = [Path(p) for p in paths]
        data = {
            'metadata': {'name': 'history_layers', 'lm_format_version': '1.1'},
            'imports': ['/' + rel(p) for p in self.paths],
            'variables': dict(extra or {}),
            'simulation': {'start_date': '1000-01-01', 'end_date': '1000-01-02', 'step_size': {'value': 1, 'unit': 'day'}},
        }
        if 'lonlat' not in data['variables']:
            data['variables']['lonlat'] = {'type': 'state', 'value': [0.0, 0.0], 'unit': 'degree'}
        self.model = _loader.fetch_data(data, 'history_layers', validate=False)
        if self.model is None:
            raise ValueError(f'cannot load {", ".join(map(str, self.paths))}: {_loader.last_error}')
        self.declared = {k: v.value for k, v in self.model.variables.items()}
        self.owner = {}
        for p in self.paths:
            for name in load(p).get('equations') or {}:
                self.owner[name] = p

    def at(self, lonlat, year, values_=None):
        """One step at the place and the year from the declared values, overridden by values_. Returns the values after the
        step and the files whose equations ran, in the order they ran."""
        m = self.model
        for k, v in self.declared.items():
            m.variables[k].value = list(v) if isinstance(v, list) else v
        m.variables['lonlat'].value = [float(lonlat[0]), float(lonlat[1])]
        for k, v in (values_ or {}).items():
            if k not in m.variables:
                raise KeyError(f'{k} is not a variable of {", ".join(map(str, self.paths))}')
            m.variables[k].value = v
        m.time = 0.0
        m._run_start_date = f'{int(year):04d}-01-01'
        m.step(m.simulator['step_size'])
        ran = []
        for name in m.fired_equations:
            f = self.owner.get(name)
            if f is not None and f not in ran:
                ran.append(f)
        return {k: v.value for k, v in m.variables.items()}, ran


def zone_files():
    return sorted((LAYERS / 'zones').glob('zone_*.yaml'))


_zones = None


def zone_of(lon, lat):
    """The zone whose equation holds the place, by the name of its file without zone_."""
    global _zones
    if _zones is None:
        _zones = [(f, Layers([f])) for f in zone_files()]
    for f, layers in _zones:
        _, ran = layers.at((lon, lat), 1000)
        if f in ran:
            return f.stem[len('zone_'):]
    raise ValueError(f'no zone for {lon}, {lat}')
