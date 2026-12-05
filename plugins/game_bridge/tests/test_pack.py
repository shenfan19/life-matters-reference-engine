"""Tests of packs: building, the digest, verifying, installing into a packs folder, zip and unzip, and the refusals in SCS mode.
Run from anywhere:

    python plugins/game_bridge/tests/test_pack.py

The sim packs need the models repository next to this repository (or LM_MODELS_PATH) and node; without them those checks say they skip.
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(PLUGIN))
sys.path.insert(0, PLUGIN)
import backend as be  # noqa: E402
import pack as pk  # noqa: E402

MODELS = os.environ.get('LM_MODELS_PATH') or os.path.join(os.path.dirname(ROOT), 'life-matters-models', 'models')
failed = []


def check(name, ok, detail=''):
    print(('pass ' if ok else 'FAIL ') + name + (('  ' + str(detail)) if detail else ''))
    if not ok:
        failed.append(name)


def main():
    tmp = tempfile.mkdtemp(prefix='temp_pack_test_')
    try:
        store = os.path.join(tmp, 'store')
        # an opt pack needs nothing but its file
        o1 = pk.build_opt(os.path.join(be.OPTS, 'glycemic_activity.opt.yaml'), store)
        check('an opt pack is written with its head', o1['pack_id'] == 'glycemic_activity@1' and o1['kind'] == 'opt' and o1['status'] == 'verified'
              and os.path.isfile(os.path.join(store, o1['pack_id'], 'opt.json')))
        o2 = pk.build_opt(os.path.join(be.OPTS, 'glycemic_activity.opt.yaml'), store)
        check('the digest does not depend on when the pack was built', o1['digest'] == o2['digest'])
        bad = os.path.join(tmp, 'bad.opt.yaml')
        with open(bad, 'w', encoding='utf-8') as f:
            f.write('id: broken\nkind: rollout\nobjective: {}\n')
        try:
            pk.build_opt(bad, store)
            refused = False
        except pk.PackError as e:
            refused = any('horizon_minutes' in p for p in e.problems)
        check('an opt file that misses what its kind needs is refused', refused)

        folder = os.path.join(store, o1['pack_id'])
        check('an untouched pack verifies', pk.verify(folder) == [])
        with open(os.path.join(folder, 'opt.json'), 'a', encoding='utf-8') as f:
            f.write(' ')
        check('a changed pack fails to verify', pk.verify(folder) != [])
        pk.build_opt(os.path.join(be.OPTS, 'glycemic_activity.opt.yaml'), store)

        # zip and unzip
        name, data = pk.zip_pack(folder)
        other = os.path.join(tmp, 'other_store')
        head = pk.unzip_pack(data, other)
        check('a zipped pack unzips into another store unchanged', name == 'glycemic_activity@1.zip' and head['digest'] == o1['digest']
              and pk.verify(os.path.join(other, head['pack_id'])) == [])

        # install into a packs folder
        target = os.path.join(tmp, 'game', 'packs')
        slots = pk.install(folder, target, 'decide')
        check('install copies the pack and points the slot at it', slots['slots'] == {'decide': 'glycemic_activity@1'}
              and pk.verify(os.path.join(target, 'glycemic_activity@1')) == [])
        os.makedirs(os.path.join(target, 'old@1'))
        with open(os.path.join(target, 'old@1', 'pack.json'), 'w', encoding='utf-8') as f:
            json.dump({'pack_id': 'old@1', 'kind': 'opt'}, f)
        os.makedirs(os.path.join(target, 'notes'))
        pk.install(folder, target, 'decide')
        check('install removes a pack no slot names, and leaves other folders alone',
              not os.path.isdir(os.path.join(target, 'old@1')) and os.path.isdir(os.path.join(target, 'notes')))

        # sim packs
        if os.path.isdir(MODELS) and shutil.which('node'):
            lib = be.open_library(MODELS)
            s = pk.build_sim(be.system_path('diabetes_care'), lib, store)
            names = {c['name']: c['result'] for c in s['checks']}
            check('a sim pack passes compose, runs and parity', names == {'compose': 'pass', 'runs': 'pass', 'parity': 'pass', 'anchors': 'skipped'}
                  and s['status'] == 'verified', names)
            h = s['handles'].get('carb_intake', {})
            check('pack.json gives each handle its mode, variables, unit and reference', h.get('mode') == 'total' and h.get('vars') and 'reference' in h and 'unit' in h, h)
            check('pack.json names the sim runtime and its versions', s['versions']['package'] == 'lm-sim' and s['versions']['contract'] == 1)
            s2 = pk.build_sim(be.system_path('diabetes_care'), lib, store)
            check('a sim pack built twice has the same digest', s['digest'] == s2['digest'])
            js = pk.run_js(os.path.join(store, s['pack_id']), 600, 60)
            check('the JavaScript core runs the pack', len(js['series']) == 11 and all(0 <= x <= 1 for p in js['series'] for x in p['readouts'].values()))
        else:
            print('skip the sim packs: the models repository or node is not here')

        # SCS mode refuses every write
        old = be.SCS_MODE
        be.SCS_MODE = True
        try:
            g = be.GameBridge(None)
            refusals = [g.endpoint_pack({'source': 'diabetes_care'}), g.endpoint_install({'target': 'x'}), g.endpoint_save_target({'target': 'x', 'slots': {}}),
                        g.endpoint_upload({'zip_base64': data})]
            check('in SCS mode pack, install, save_target and upload are refused', all(not r['success'] for r in refusals))
        finally:
            be.SCS_MODE = old
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\n' + ('all passed' if not failed else f'{len(failed)} failed: {failed}'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
