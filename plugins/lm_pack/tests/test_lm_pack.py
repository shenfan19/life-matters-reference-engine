"""Tests of lm_pack on a small library written here, and on the Care for You body of the model library when it is present.

    python -m pytest plugins/lm_pack/tests -q
"""
import json
import os
import shutil
import subprocess
import sys
import importlib.util
import base64
import zipfile

import pytest
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, PLUGIN)
import lm_pack as lp  # noqa: E402

BACKEND_SPEC = importlib.util.spec_from_file_location('lm_pack_backend_test', os.path.join(PLUGIN, 'backend.py'))
lm_pack_backend = importlib.util.module_from_spec(BACKEND_SPEC)
sys.modules[BACKEND_SPEC.name] = lm_pack_backend
BACKEND_SPEC.loader.exec_module(lm_pack_backend)

TANK = {
    'metadata': {'name': 'tank', 'version': '1', 'lm_format_version': '1.1', 'description': 'A tank filled at times and drained in proportion.'},
    'variables': {
        'k': {'type': 'parameter', 'value': 0.1, 'unit': '1/hour'},
        'inflow': {'type': 'input', 'value': 0, 'unit': 'L'},
        'lamp': {'type': 'input', 'value': 0, 'unit': 'dimensionless'},
        'level': {'type': 'state', 'value': 10, 'unit': 'L', 'bounds': [0, 100]},
        'shown': {'type': 'state', 'value': 0, 'unit': 'fraction'},
    },
    'equations': {
        'fill': {'priority': 10, 'step_unit': 'hour', 'dynamics': {'level': 'level + inflow - step * k * level'}},
        'show': {'priority': -10, 'dynamics': {'shown': 'level / 100 + lamp'}},
    },
    'simulation': {
        'start_date': '2026-01-01', 'end_date': '2026-01-03', 'step_size': {'value': 10, 'unit': 'minute'},
        'output_variables': ['shown', 'level'],
        'plans': [{'id': 'default', 'regimens': [
            {'variable': 'inflow', 'time_start': '08:00', 'time_end': '09:00', 'value': 6},
            {'variable': 'lamp', 'value': 0, 'delivery': 'level'}]}],
    },
    'optimization': {
        'method': 'nsga2', 'start_date': '2026-01-01', 'end_date': '2026-01-02',
        'objectives': [{'variable': 'level', 'metric': 'mean', 'direction': 'minimize'}],
        'startpoint': {'regimens': [{'variable': 'inflow', 'time_start': '12:00', 'time_end': '12:10', 'optimize': {'value': [0, 10]}}]},
    },
}


@pytest.fixture()
def lib(tmp_path):
    root = tmp_path / 'models'
    (root / 'games' / 'demo' / 'people').mkdir(parents=True)
    (root / 'games' / 'demo' / 'tank.yaml').write_text(yaml.safe_dump(TANK, sort_keys=False), encoding='utf-8')
    person = {'metadata': {'name': 'ada', 'version': '1'}, 'imports': ['games/demo/tank'],
              'variables': {'k': {'type': 'parameter', 'value': 0.2}}, 'simulation': {'mc': {'seed': 7}}}
    (root / 'games' / 'demo' / 'people' / 'ada.yaml').write_text(yaml.safe_dump(person, sort_keys=False), encoding='utf-8')
    bad = {'metadata': {'name': 'bob', 'version': '1'}, 'imports': ['games/demo/tank'],
           'equations': {'extra': {'dynamics': {'level': 'level * 2'}}}}
    (root / 'games' / 'demo' / 'people' / 'bob.yaml').write_text(yaml.safe_dump(bad, sort_keys=False), encoding='utf-8')
    return str(root)


def head_of(folder):
    with open(os.path.join(folder, 'pack.json'), encoding='utf-8') as f:
        return json.load(f)


def test_sim_pack_face_and_checks(lib, tmp_path):
    folder = lp.build_sim('games/demo/tank', ['games/demo/people/ada'], str(tmp_path / 'out'), lib)
    head = head_of(folder)
    assert head['pack_id'] == 'tank@1' and head['kind'] == 'sim' and head['step_minutes'] == 10
    assert head['inputs']['inflow']['delivery'] == 'total' and head['inputs']['lamp']['delivery'] == 'level'
    assert list(head['outputs']) == ['shown', 'level']
    assert head['versions'] == {'package': 'lm-sim', 'runtime': '0.2.0', 'contract': 2}
    assert {c['name']: c['result'] for c in head['checks']} == {'runs': 'pass', 'parity': 'pass', 'parity ada': 'pass'}
    with open(os.path.join(folder, 'people.json'), encoding='utf-8') as f:
        people = json.load(f)
    assert people['ada']['overrides'] == {'k': 0.2} and people['ada']['seed'] == 7
    with open(os.path.join(folder, 'model.json'), encoding='utf-8') as f:
        model = json.load(f)
    assert 'optimization' not in model and 'imports' not in model


def test_digest_does_not_depend_on_build_time(lib, tmp_path):
    a = head_of(lp.build_sim('games/demo/tank', [], str(tmp_path / 'a'), lib))
    b = head_of(lp.build_sim('games/demo/tank', [], str(tmp_path / 'b'), lib))
    assert a['digest'] == b['digest'] and a['signature'] == b['signature']


def test_person_that_changes_equations_is_refused(lib, tmp_path):
    with pytest.raises(lp.PackError) as e:
        lp.build_sim('games/demo/tank', ['games/demo/people/bob'], str(tmp_path / 'out'), lib)
    assert 'changes equations' in str(e.value)


def test_opt_pack_from_the_optimization_block(lib, tmp_path):
    sim = lp.build_sim('games/demo/tank', [], str(tmp_path / 'out'), lib)
    folder = lp.build_opt('games/demo/tank', sim, str(tmp_path / 'out'), lib, grid=3)
    with open(os.path.join(folder, 'opt.json'), encoding='utf-8') as f:
        spec = json.load(f)
    assert spec['kind'] == 'rollout' and spec['for_sim'] == 'tank@1' and spec['horizon_minutes'] == 1440
    assert spec['decisions'][0]['variable'] == 'inflow' and spec['decisions'][0]['values'] == [0.0, 5.0, 10.0]
    head = head_of(folder)
    assert head['for_signature'] == head_of(sim)['signature']
    assert head['checks'][0]['result'] == 'pass' and 'chose inflow=0 among' in head['checks'][0]['detail']


def test_deploy_installs_packs_slots_and_runtime(lib, tmp_path):
    lm = tmp_path / 'game' / 'lm'
    lm.mkdir(parents=True)
    (lm / 'deploy.yaml').write_text(yaml.safe_dump({'slots': {
        'body': {'sim': 'games/demo/tank', 'people': ['games/demo/people/ada']},
        'plan': {'opt': 'games/demo/tank', 'for': 'games/demo/tank'}}}), encoding='utf-8')
    (lm / 'packs' / 'old@1').mkdir(parents=True)
    ids = lp.deploy(str(lm), lib)
    assert ids == {'body': 'tank@1', 'plan': 'tank_opt@1'}
    assert sorted(os.listdir(lm / 'packs')) == ['tank@1', 'tank_opt@1']
    assert json.loads((lm / 'slots.json').read_text(encoding='utf-8')) == {'slots': ids}
    assert lp.check_runtime(str(lm)) == []
    (lm / 'runtime' / 'sim' / 'lm_core.js').write_text('// edited', encoding='utf-8')
    assert lp.check_runtime(str(lm))
    with pytest.raises(lp.PackError):
        lp.deploy(str(lm), lib)


def test_deploy_selected_config_can_be_repeated(lib, tmp_path):
    lm = tmp_path / 'game' / 'lm'
    lm.mkdir(parents=True)
    (lm / 'adapter.yaml').write_text('needs: {}\n', encoding='utf-8')
    config = {'slots': {'body': {'sim': 'games/demo/tank', 'people': ['games/demo/people/ada']},
                        'plan': {'opt': 'games/demo/tank', 'for': 'games/demo/tank'}}}
    ids1 = lp.deploy(str(lm), lib, config=config)
    ids2 = lp.deploy(str(lm), lib, config=config)
    assert ids1 == ids2 == {'body': 'tank@1', 'plan': 'tank_opt@1'}
    assert yaml.safe_load((lm / 'deploy.yaml').read_text(encoding='utf-8')) == config
    assert json.loads((lm / 'slots.json').read_text(encoding='utf-8')) == {'slots': ids2}


def test_download_model_sim_and_opt_build_three_separate_artifacts(lib):
    from types import SimpleNamespace
    plugin = lm_pack_backend.LmPack(SimpleNamespace(models_directory=lib))
    inputs = {'sim': 'games/demo/tank', 'people': ['games/demo/people/ada']}
    overview = plugin.endpoint_model_overview({'sim': 'games/demo/tank'})
    model = plugin.endpoint_download_model_pack(inputs)
    sim = plugin.endpoint_download_sim({'sim': 'games/demo/tank'})
    opt = plugin.endpoint_download_opt({'sim': 'games/demo/tank'})
    assert model['success'] and model['slots'] == {'body': 'tank@1'}
    assert overview['success'] and overview['counts']['inputs'] == 2 and overview['counts']['outputs'] == 2
    assert [x['path'] for x in overview['people']] == ['games/demo/people/ada']
    model_zip = zipfile.ZipFile(__import__('io').BytesIO(base64.b64decode(model['zip_base64'])))
    assert 'lm/packs/tank@1/model.json' in model_zip.namelist() and 'lm/packs/tank@1/people.json' in model_zip.namelist()
    pack = json.loads(model_zip.read('lm/packs/tank@1/pack.json'))
    assert list(pack['outputs']) == ['shown', 'level']
    people = json.loads(model_zip.read('lm/packs/tank@1/people.json'))
    assert 'ada' in people
    assert sim['success'] and sim['filename'] == 'lm-sim-runtime.zip'
    sim_zip = zipfile.ZipFile(__import__('io').BytesIO(base64.b64decode(sim['zip_base64'])))
    assert 'lm/runtime/sim/index.js' in sim_zip.namelist()
    assert not any(x.startswith('lm/packs/') for x in sim_zip.namelist())
    assert opt['success'] and opt['slots'] == {'body': 'tank@1', 'diet': 'tank_opt@1'}
    opt_zip = zipfile.ZipFile(__import__('io').BytesIO(base64.b64decode(opt['zip_base64'])))
    assert 'lm/packs/tank_opt@1/opt.json' in opt_zip.namelist()
    assert 'lm/runtime/opt/index.js' in opt_zip.namelist()
    assert not any(x.startswith('lm/packs/tank@1/') for x in opt_zip.namelist())


def test_model_overview_supports_month_step(lib):
    from types import SimpleNamespace
    monthly = json.loads(json.dumps(TANK))
    monthly['metadata']['name'] = 'monthly_tank'
    monthly['simulation']['step_size'] = {'value': 1, 'unit': 'month'}
    path = os.path.join(lib, 'games', 'demo', 'monthly_tank.yaml')
    with open(path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(monthly, f, sort_keys=False)
    plugin = lm_pack_backend.LmPack(SimpleNamespace(models_directory=lib))
    overview = plugin.endpoint_model_overview({'sim': 'games/demo/monthly_tank'})
    assert overview['success'] and overview['runtime_supported']
    assert overview['step_value'] == 1 and overview['step_unit'] == 'month'
    assert overview['step_minutes'] == 43200


def test_plugin_is_visible_and_lists_models_and_overview():
    manifest = yaml.safe_load(open(os.path.join(PLUGIN, 'manifest.yaml'), encoding='utf-8'))
    assert manifest['ui']['type'] == 'bundle' and manifest['ui']['root'] == 'dist'
    assert os.path.isfile(os.path.join(PLUGIN, 'dist', manifest['ui']['entry']))
    lib = lp.models_dir()
    if not os.path.isdir(os.path.join(lib, 'games', 'care')):
        pytest.skip('Care models are not in this engine library')
    from types import SimpleNamespace
    plugin = lm_pack_backend.LmPack(SimpleNamespace(models_directory=lib))
    catalog = plugin.endpoint_catalog({})
    assert any(m['path'] == 'games/care/care_body' and m['sim'] and m['opt'] for m in catalog['models'])
    assert not next(m for m in catalog['models'] if m['path'] == 'games/care/cond_diabetes')['sim']
    assert not next(m for m in catalog['models'] if m['path'] == 'games/care/daily_needs')['sim']
    overview = plugin.endpoint_model_overview({'sim': 'games/care/care_body'})
    assert overview['success'] and overview['counts']['outputs'] > 0
    assert any(p['path'] == 'games/care/people/paternal_grandpa' for p in overview['people'])
    assert any(p['path'] == 'games/care/people/diabetes_advanced' for p in overview['people'])


def test_runtime_conformance():
    node = shutil.which('node')
    if not node:
        pytest.skip('node is not available')
    p = subprocess.run([node, os.path.join(HERE, 'conformance.mjs')], capture_output=True, text=True, encoding='utf-8')
    assert p.returncode == 0, p.stdout + p.stderr


CARE = os.path.join(lp.models_dir(), 'games', 'care', 'care_body.yaml')


@pytest.mark.skipif(not os.path.isfile(CARE), reason='the Care body is not in this model library')
def test_care_body(tmp_path):
    sim = lp.build_sim('games/care/care_body', ['games/care/people/paternal_grandpa'], str(tmp_path))
    head = head_of(sim)
    assert all(c['result'] == 'pass' for c in head['checks'])
    opt = head_of(lp.build_opt('games/care/care_body', sim, str(tmp_path)))
    assert opt['checks'][0]['result'] == 'pass'


POINT = {
    'metadata': {'name': 'village_1315', 'lm_format_version': '1.0', 'surroundings': {'id': 'village_1315', 'years': [1314, 1316]}},
    'variables': {'food_delta': {'type': 'input', 'value': 0.0, 'unit': 'yearly need'},
                  'food_poor': {'type': 'parameter', 'value': 0.9, 'unit': 'yearly need'}},
    'simulation': {'start_date': '1314-01-01', 'end_date': '1316-12-31', 'step_size': {'value': 1, 'unit': 'day'},
                   'plans': [{'id': 'history', 'regimens': [{'variable': 'food_delta', 'value': -0.3, 'delivery': 'level',
                                                             'date_range': ['1315-01-01', '1315-12-31']}]}]},
}


def test_deploy_writes_facts_pack_outside_the_slots(lib, tmp_path):
    root = os.path.join(lib, 'history', 'points', 'demo')
    os.makedirs(root)
    with open(os.path.join(root, 'village_1315.yaml'), 'w', encoding='utf-8') as f:
        f.write(yaml.safe_dump(POINT, sort_keys=False))
    lm = tmp_path / 'game' / 'lm'
    lm.mkdir(parents=True)
    (lm / 'deploy.yaml').write_text(yaml.safe_dump({'facts': {'points': ['history/points/demo/village_1315']}}), encoding='utf-8')
    ids = lp.deploy(str(lm), lib)
    assert ids == {'facts': 'facts'}
    assert json.loads((lm / 'slots.json').read_text(encoding='utf-8')) == {'slots': {}}
    assert not (lm / 'runtime').exists()
    head = head_of(lm / 'packs' / 'facts')
    assert head['kind'] == 'facts' and head['status'] == 'draft'
    assert head['entries'] == [{'id': 'village_1315', 'file': 'village_1315.yaml', 'source': 'history/points/demo/village_1315'}]
    got = yaml.safe_load((lm / 'packs' / 'facts' / 'village_1315.yaml').read_text(encoding='utf-8'))
    assert got['metadata']['surroundings'] == POINT['metadata']['surroundings']


def test_cell_id():
    assert lp.cell_id(32, 30, 150) == 'grid_e32_n30_150'
    assert lp.cell_id(-72, -14, 1300) == 'grid_w72_s14_1300'


def test_facts_cell_from_the_world_grid(tmp_path):
    H, _ = lp.history_tools()
    if not (H.GRID / 'grid.json').is_file():
        pytest.skip('the world grid of the model library is not present')
    folder = lp.build_facts({'cells': [[32, 30, 150, 152]]}, str(tmp_path))
    head = head_of(folder)
    assert head['status'] == 'draft' and head['entries'][0]['id'] == 'grid_e32_n30_150'
    assert head['grid']['cell_size_degrees'] > 0
    point = yaml.safe_load(open(os.path.join(folder, 'grid_e32_n30_150.yaml'), encoding='utf-8'))
    assert point['metadata']['surroundings']['realm'] == 'grid'
