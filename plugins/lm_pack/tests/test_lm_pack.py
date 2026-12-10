"""Tests of lm_pack on a small library written here, and on the Care for You body of the model library when it is present.

    python -m pytest plugins/lm_pack/tests -q
"""
import json
import os
import shutil
import subprocess
import sys

import pytest
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
sys.path.insert(0, PLUGIN)
import lm_pack as lp  # noqa: E402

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
