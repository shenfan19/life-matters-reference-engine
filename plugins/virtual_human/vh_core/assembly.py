"""Assembling a body out of the components of the model library and running it.

This is the one file of vh_core that knows how the virtual human is put together,
and the only one that imports the stability ladder of the model library. ADR 0185
puts assembling, running and reading out in vh_core; the ladder already does the
assembling, so until its assembling half moves here, the dependency stays, fenced
into this file. Everything above this module sees only `Body`.

No physiological equation or coefficient appears here (ADR 0185 point 1): a body
is the component files of the library, named, loaded and advanced.
"""
from __future__ import annotations

import os
import pathlib
import sys
from dataclasses import dataclass, field

import numpy as np

ENGINE_ROOT = pathlib.Path(os.environ.get('LM_ENGINE_PATH') or pathlib.Path(__file__).resolve().parents[3])


def _models_dir() -> pathlib.Path:
    p = os.environ.get('LM_MODELS_PATH')
    if p:
        return pathlib.Path(p).resolve()
    link = ENGINE_ROOT / 'models'
    if link.exists():
        return link.resolve()
    raise RuntimeError('the model library was not found: set LM_MODELS_PATH')


def _ladder():
    """The stability ladder module of the model library, imported once."""
    d = _models_dir() / 'test_validation/human_body_stability'
    if not d.is_dir():
        raise RuntimeError(f'the stability ladder was not found under {d}')
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    if str(ENGINE_ROOT) not in sys.path:
        sys.path.insert(0, str(ENGINE_ROOT))
    import human_body_stability_ladder as ladder  # noqa: E402
    return ladder


# The fourteen system components of the base body, in the order the library lists them.
# `appetite` and `disease` are optional components and are not part of the base body
# (ADR 0186 point 5); a preset names them when it wants them.
BASE_SYSTEMS = ('digestive', 'body', 'neuroendo', 'glucose', 'hepatic', 'lipid', 'cardio',
                'resp', 'renal', 'msk', 'immune', 'nervous', 'heme', 'aging')
OPTIONAL_SYSTEMS = ('appetite', 'disease')


@dataclass
class Body:
    """One assembled body, ready to be advanced over an input schedule."""
    systems: tuple
    states: tuple
    scenario_path: pathlib.Path
    component_files: dict = field(default_factory=dict)
    _runner: object = None
    _ladder: object = None

    def reference_input(self, var: str) -> float:
        return self._ladder.input_ref(self._info, self._owner, var)

    def initial_values(self, outs=None) -> dict:
        return self._runner.initial_values(outs or self.states)

    def advance(self, plan_id: str, days: int, step_days: float = 1.0, outs=None,
                initial: dict | None = None, freeze=()) -> dict:
        """Run one plan and return {variable: series over the steps}."""
        outs = tuple(outs or self.states)
        n_steps = int(round(days / step_days))
        arr = self._runner.run(plan_id, n_steps, list(outs), perturb=initial or None, freeze=tuple(freeze))
        return {v: arr[:, i] for i, v in enumerate(outs)}


def component_digest(systems) -> dict:
    """sha256 of every component file the body is made of, so a run says which body it was."""
    import hashlib
    ladder = _ladder()
    comp = _models_dir() / os.environ.get('LM_STAB_COMP_REL', 'references/medical/physiology/human_body')
    stems = [ladder.INPUTS_STEM] + [ladder.SYSTEMS[s] for s in systems]
    out = {}
    for stem in stems:
        f = comp / f'{stem}.yaml'
        out[stem] = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None
    return out


def assemble(systems, plans, days: int, step_days: float, scenario_path: pathlib.Path,
             name: str = 'vh_run') -> Body:
    """Write the scenario file for this body and load it.

    `plans` is [{'id': ..., 'segs': {input_var: [(day_from, day_to, value), ...]}}].
    The scenario file is written where the caller says — a run directory, not the
    model library: the library holds the body, not the experiments done on it.
    """
    ladder = _ladder()
    systems = tuple(systems)
    unknown = [s for s in systems if s not in ladder.SYSTEMS]
    if unknown:
        raise RuntimeError(f'unknown system component(s): {", ".join(unknown)}')
    docs, owner, info = ladder.load_registry()
    d = ladder.scenario_dict(docs, info, owner, systems,
                             [dict(p, kind='x') for p in plans], step_days, days, name,
                             description='virtual human run, written by vh_core')
    # The ladder writes its scenarios inside the library, where a bare `references/...`
    # import resolves. A run directory is outside it, so the imports are rewritten as
    # rooted paths, which LM format 1.1 resolves from the root of the library (ADR 0178).
    d['imports'] = [i if i.startswith(('/', '.')) else '/' + i for i in d['imports']]
    d['metadata']['lm_format_version'] = '1.1'
    scenario_path.parent.mkdir(parents=True, exist_ok=True)
    ladder.dump_yaml(d, scenario_path)
    body = Body(systems=systems, states=tuple(ladder.state_vars(docs, systems)),
                scenario_path=scenario_path, component_files=component_digest(systems))
    body._ladder = ladder
    body._info, body._owner = info, owner
    body._runner = ladder.Runner(scenario_path)
    return body


def reference_individual(sex: str = 'male') -> dict:
    """The initial values of a reference individual, from the model library.

    These are part of the body, so they are the library's data and not the plugin's
    (ADR 0185 point 1). The male reference individual is the declared value of every
    component variable, so it needs no overrides. The female one is a set of initial
    values the library keeps beside its anchor tests.
    """
    sex = (sex or 'male').lower()
    if sex in ('m', 'male', '男'):
        return {}
    if sex not in ('f', 'female', '女'):
        raise RuntimeError(f'a reference individual is male or female, not {sex!r}')
    d = _models_dir() / 'test_validation/human_body_realism'
    if str(d) not in sys.path:
        sys.path.insert(0, str(d))
    _ladder()                                                     # the ladder is vh_lib's own import
    import vh_lib                                                 # noqa: E402
    return dict(vh_lib.FEMALE_INIT)


def active_inputs(systems) -> list:
    """The input variables a body of these components actually reads."""
    ladder = _ladder()
    docs, owner, info = ladder.load_registry()
    return sorted(ladder.active_inputs(info, owner, tuple(systems)))
