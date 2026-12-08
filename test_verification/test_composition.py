"""Regression test for compositions of models (ADR 0174): a model loaded from data with its imports, POST
/api/composition with its sources, outputs and conflicts, and a run of a composition given as data. The models are
written into a temporary models directory, so the test does not depend on the model library."""

import sys
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from reference_engine.src.reference_engine import ReferenceEngine  # noqa: E402
# See test_plugin_framework.py for why reference_engine/src goes in after the package import.
sys.path.insert(0, str(ROOT / 'reference_engine' / 'src'))
sys.path.insert(0, str(ROOT / 'reference_engine'))
import app_state  # noqa: E402
from src.loader_engine import LoaderEngine  # noqa: E402
from routes import composition as composition_routes  # noqa: E402
from routes import simulation as simulation_routes  # noqa: E402

HEADER = """metadata:
  name: {name}
  lm_format_version: "1.0"
  description: {{problem: p, result: r, limitations: l}}
"""

HEATER = HEADER.format(name='heater') + """variables:
  room_temp: {type: state, value: 15.0, unit: "C", description: Room temperature}
  setpoint: {type: parameter, value: 20.0, unit: "C", description: Setpoint}
  heating_rate: {type: parameter, value: 2.0, unit: "C/hour", description: Heating rate}
equations:
  heat:
    step_unit: hour
    condition: "room_temp < setpoint"
    dynamics:
      room_temp: "room_temp + heating_rate * step"
    priority: 1
simulation:
  step_size: {value: 1, unit: hour}
  start_date: "2026-01-01"
  end_date: "2026-01-03"
  output_variables: [room_temp]
"""

WINDOW = HEADER.format(name='window') + """variables:
  room_temp: {type: state, value: 15.0, unit: "C", description: Room temperature}
  leak_rate: {type: input, value: 0.5, unit: "C/hour", description: Heat loss}
equations:
  leak:
    step_unit: hour
    dynamics:
      room_temp: "room_temp - leak_rate * step"
    priority: 2
simulation:
  step_size: {value: 1, unit: day}
  start_date: "2026-02-01"
  end_date: "2026-03-01"
  output_variables: [room_temp, leak_rate]
  plans:
    - id: open
      label: Window open
      regimens:
        - variable: leak_rate
          time_start: "00:00"
          time_end: "24:00"
          value: 1.0
optimization:
  method: nsga2
  objectives:
    - variable: room_temp
      metric: final
      direction: maximize
"""

# declares setpoint as a state, where the heater declares a parameter
CLASH = HEADER.format(name='clash') + """variables:
  setpoint: {type: state, value: 20.0, unit: "C", description: Setpoint}
equations:
  drift:
    step_unit: hour
    dynamics:
      setpoint: "setpoint"
    priority: 3
"""

HEATER_KEY, WINDOW_KEY, CLASH_KEY = 'fx/heater.yaml', 'fx/window.yaml', 'fx/clash.yaml'


@pytest.fixture
def models_dir(tmp_path):
    d = tmp_path / 'models'
    (d / 'fx').mkdir(parents=True)
    for name, text in (('heater', HEATER), ('window', WINDOW), ('clash', CLASH)):
        (d / 'fx' / f'{name}.yaml').write_text(text, encoding='utf-8')
    return d


@pytest.fixture
def client(models_dir):
    saved = (app_state.loader_engine, app_state.engine, app_state.MODELS_DIR)
    app_state.loader_engine = LoaderEngine(models_directory=str(models_dir))
    app_state.engine = ReferenceEngine(models_directory=str(models_dir))
    app_state.MODELS_DIR = models_dir
    app = FastAPI()
    app.include_router(composition_routes.router)
    app.include_router(simulation_routes.router)
    yield TestClient(app)
    app_state.loader_engine, app_state.engine, app_state.MODELS_DIR = saved


def test_a_model_given_as_data_resolves_its_imports(models_dir):
    loader = LoaderEngine(models_directory=str(models_dir))
    model = loader.fetch_data({'imports': ['fx/heater', 'fx/window']}, 'composition')
    assert model is not None, loader.last_error
    assert set(model.equations) == {'heat', 'leak'}
    assert model.provenance['equations'] == {'heat': 'fx/heater', 'leak': 'fx/window'}


def test_sources_default_to_the_first_member_that_has_each_block(client):
    r = client.post('/api/composition', json={'members': [HEATER_KEY, WINDOW_KEY]}).json()
    assert r['success'] is True, r
    assert r['sources'] == {'simulation': HEATER_KEY, 'plans': WINDOW_KEY, 'optimization': WINDOW_KEY}
    sim = r['raw']['simulation']
    assert sim['start_date'] == '2026-01-01' and sim['step_size'] == {'value': 1, 'unit': 'hour'}
    assert [p['id'] for p in sim['plans']] == ['open']
    # the outputs of every member, in member order
    assert sim['output_variables'] == ['room_temp', 'leak_rate']
    assert r['raw']['imports'] == ['fx/heater', 'fx/window']
    # both members update room_temp
    assert r['conflicts']['shared_writes'] == [{'variable': 'room_temp', 'files': ['fx/heater', 'fx/window']}]
    assert yaml.safe_load(r['yaml_text']) == r['raw']


def test_each_block_comes_from_the_member_chosen_or_none(client):
    r = client.post('/api/composition', json={
        'members': [HEATER_KEY, WINDOW_KEY],
        'sources': {'simulation': WINDOW_KEY, 'plans': '', 'optimization': ''},
    }).json()
    assert r['sources'] == {'simulation': WINDOW_KEY, 'plans': None, 'optimization': None}
    assert r['raw']['simulation']['start_date'] == '2026-02-01'
    assert r['raw']['simulation']['plans'] == []
    assert 'optimization' not in r['raw']


def test_a_variable_with_two_types_blocks_the_composition(client):
    r = client.post('/api/composition', json={'members': [HEATER_KEY, CLASH_KEY]}).json()
    assert r['success'] is False
    assert r['conflicts']['type_mismatch'] == [{'variable': 'setpoint', 'types': {HEATER_KEY: 'parameter', CLASH_KEY: 'state'}}]
    assert 'resolved' not in r


def test_a_composition_needs_two_distinct_members(client):
    assert client.post('/api/composition', json={'members': [HEATER_KEY]}).status_code == 400
    assert client.post('/api/composition', json={'members': [HEATER_KEY, HEATER_KEY]}).status_code == 400


def test_a_composition_given_as_data_runs(client):
    raw = client.post('/api/composition', json={'members': [HEATER_KEY, WINDOW_KEY]}).json()['raw']
    r = client.post('/api/simulation/start', json={'model_name': 'composition', 'model': raw, 'time_hours': 48, 'step_size': 3600})
    assert r.status_code == 200, r.text
    data = r.json()['data']
    assert data['total_steps'] == 48
    assert data['output_variables'] == ['room_temp', 'leak_rate']
