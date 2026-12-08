"""A composition of models (ADR 0174): the models selected together in the GUI, run as one.

A composition is a scenario file that is not written: it imports its members in order, and its settings are those of
one member each. The simulation settings (step, dates) come from one member, the plans from one member, and the
optimization block from one member; the output variables are those of every member. Saved, the same data is a
scenario file that the engine loads the same way.
"""

import logging
from typing import Any, Dict, List, Optional

import yaml
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

import app_state
from src.model_serialization import model_to_dict

logger = logging.getLogger(__name__)
router = APIRouter()

# the settings a composition takes from one member each
BLOCKS = ('simulation', 'plans', 'optimization')
# the name a composition runs under
COMPOSITION_NAME = 'composition'


class CompositionRequest(BaseModel):
    # the members in import order, as the library lists them, e.g. "papers/lm_format/banister/banister_validation.yaml"
    members: List[str]
    # for each block, the member it comes from: a member key, "" for none, or missing for the first member that has it
    sources: Dict[str, Optional[str]] = {}


def _split_key(key: str):
    """The folder and the name of a library key, and the path an import names it by."""
    path = key.replace('\\', '/')
    if path.startswith('models/'):
        path = path[len('models/'):]
    for suffix in ('.yaml', '.yml'):
        if path.lower().endswith(suffix):
            path = path[: -len(suffix)]
    folder, _, name = path.rpartition('/')
    return (folder or None), name, path


def _has_block(merged: Dict[str, Any], block: str) -> bool:
    sim = merged.get('simulation') if isinstance(merged.get('simulation'), dict) else {}
    if block == 'simulation':
        return bool(sim)
    if block == 'plans':
        return bool(sim.get('plans'))
    return bool(merged.get('optimization'))


def build_composition(members: List[str], sources: Dict[str, Optional[str]]) -> Dict[str, Any]:
    """The data of the composition, the sources it took, what each member has, and the conflicts between members."""
    loader = app_state.loader_engine
    if loader is None:
        raise HTTPException(status_code=503, detail="Models system not initialized")
    if len(members) < 2:
        raise HTTPException(status_code=400, detail="A composition has at least two members")
    if len(set(members)) != len(members):
        raise HTTPException(status_code=400, detail="A member is listed twice")
    for key in members:
        if key.startswith('session/'):
            raise HTTPException(status_code=400, detail=f"{key} is not in the library and cannot be imported")

    merged: Dict[str, Dict[str, Any]] = {}
    for key in members:
        folder, name, _ = _split_key(key)
        try:
            merged[key] = loader.merged_data(name, folder)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"{key}: {e}")

    has = {key: {b: _has_block(merged[key], b) for b in BLOCKS} for key in members}
    chosen: Dict[str, Optional[str]] = {}
    for block in BLOCKS:
        wanted = sources.get(block)
        if wanted == '':
            chosen[block] = None
        elif wanted in has and has[wanted][block]:
            chosen[block] = wanted
        else:
            chosen[block] = next((k for k in members if has[k][block]), None)

    simulation: Dict[str, Any] = {}
    if chosen['simulation']:
        simulation = {k: v for k, v in merged[chosen['simulation']]['simulation'].items() if k != 'plans'}
    # the outputs of every member, in member order
    outputs: List[str] = []
    for key in members:
        sim = merged[key].get('simulation') if isinstance(merged[key].get('simulation'), dict) else {}
        for v in sim.get('output_variables') or []:
            if v not in outputs:
                outputs.append(v)
    simulation.pop('output_types', None)
    if outputs:
        simulation['output_variables'] = outputs
    else:
        simulation.pop('output_variables', None)
    simulation['plans'] = merged[chosen['plans']]['simulation']['plans'] if chosen['plans'] else []

    names = [_split_key(k)[1] for k in members]
    data: Dict[str, Any] = {
        'metadata': {
            'name': COMPOSITION_NAME,
            'description': {'problem': 'A composition of ' + ', '.join(names) + '.'},
            'composition': {
                'members': members,
                'sources': {b: chosen[b] for b in BLOCKS},
            },
        },
        'imports': [_split_key(k)[2] for k in members],
        'simulation': simulation,
    }
    if chosen['optimization']:
        data['optimization'] = merged[chosen['optimization']]['optimization']

    # the same variable declared with different types by two members cannot be run
    types: Dict[str, Dict[str, str]] = {}
    for key in members:
        for var, spec in (merged[key].get('variables') or {}).items():
            if isinstance(spec, dict) and spec.get('type'):
                types.setdefault(var, {})[key] = str(spec['type'])
    type_mismatch = [{'variable': v, 'types': t} for v, t in types.items() if len(set(t.values())) > 1]

    return {'data': data, 'sources': chosen, 'blocks': has, 'type_mismatch': type_mismatch}


def _shared_writes(model) -> List[Dict[str, Any]]:
    """The variables that equations of more than one file update; each is updated more than once a step."""
    eq_sources = (getattr(model, 'provenance', {}) or {}).get('equations', {})
    writers: Dict[str, List[str]] = {}
    for eq_name, eq in model.equations.items():
        label = eq_sources.get(eq_name, '')
        for var in (eq.dynamics or {}).keys():
            files = writers.setdefault(var, [])
            if label not in files:
                files.append(label)
    return [{'variable': v, 'files': f} for v, f in writers.items() if len(f) > 1]


@router.post("/api/composition")
async def compose(request: CompositionRequest):
    """Builds the composition of the given members and resolves it: what the GUI shows and runs (ADR 0174)."""
    built = await run_in_threadpool(build_composition, request.members, request.sources)
    data = built['data']
    yaml_text = yaml.dump(data, allow_unicode=True, default_flow_style=False, sort_keys=False, indent=2)
    conflicts: Dict[str, Any] = {'type_mismatch': built['type_mismatch'], 'shared_writes': []}
    result: Dict[str, Any] = {
        'success': True, 'raw': data, 'yaml_text': yaml_text,
        'sources': built['sources'], 'blocks': built['blocks'], 'conflicts': conflicts,
    }
    if built['type_mismatch']:
        result['success'] = False
        result['error'] = 'Members declare the same variable with different types'
        return result
    model = await run_in_threadpool(app_state.loader_engine.fetch_data, data, COMPOSITION_NAME)
    if model is None:
        result['success'] = False
        result['error'] = app_state.loader_engine.last_error or 'The composition could not be resolved'
        return result
    conflicts['shared_writes'] = _shared_writes(model)
    result['resolved'] = model_to_dict(model)
    return result
