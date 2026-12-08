"""Game bridge plugin: lets games use LM models without knowing them, and makes the packs they read.

Endpoints (POST /api/plugins/game_bridge/<name>):
  concepts   the vocabulary, the bridge files found, and problems in them
  systems    the system files and opt files shipped in library/systems and library/opt
  compose    resolve one system and return the flat model, the bridge description and a report
  describe   compose one system and return what a pack of it would offer: readouts, handles, members, warnings
  trial      run a system on the JavaScript core of runtime/sim for some days and return the readouts
  export     compose, then export for a target: lm, lmcore, care or past (the older exports, kept)
  pack       make the pack of a system or an opt file in the pack store
  packs      the packs in the store and the record of installs
  targets    the targets of the export page: packs folders of games, their slots and runtimes
  save_target  change the slots of a target
  install    make the packs of a target's slots, copy them and the runtimes into the game, run its post step
  download   a pack of the store as a zip
  upload     a zipped pack into the store, after checking its digest

The writing endpoints (pack, save_target, install, upload) are refused in SCS mode, where the page can only download.

From a terminal, without the engine (only PyYAML is needed; packs and checks need node):
  python plugins/game_bridge/backend.py check   --models ../life-matters-models/models
  python plugins/game_bridge/backend.py compose library/systems/diabetes_care.system.yaml --models ../life-matters-models/models --out out
  python plugins/game_bridge/backend.py pack    library/systems/diabetes_care.system.yaml --models ... --out output/packs
  python plugins/game_bridge/backend.py pack    library/opt/glycemic_activity.opt.yaml --models ... --out output/packs
  python plugins/game_bridge/backend.py install <target id> --models ...
  python plugins/game_bridge/backend.py export lmcore library/systems/diabetes_care.system.yaml --models ... --out out
  python plugins/game_bridge/backend.py export care library/systems/diabetes_care.system.yaml --recipe ../care_export/recipes/diabetes.yaml --models ... --out out
  python plugins/game_bridge/backend.py export past   library/systems/diabetes_care.system.yaml --models ... --out out --instance traveler --step-days 0.25
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'tools'))
import bridge as br  # noqa: E402
import targets as tg  # noqa: E402
import pack as pk  # noqa: E402
import vendor  # noqa: E402

LIBRARY = os.path.join(HERE, 'library')
SYSTEMS = os.path.join(LIBRARY, 'systems')
OPTS = os.path.join(LIBRARY, 'opt')
ROOT = pk.ROOT

try:
    from paths import OUTPUT_DIR, SCS_MODE  # the engine's settings, when the plugin runs inside it
except Exception:
    OUTPUT_DIR, SCS_MODE = os.path.join(ROOT, 'output'), False
STORE = os.path.join(str(OUTPUT_DIR), 'packs')
TARGETS = os.path.join(STORE, 'targets.yaml')
RECORD = os.path.join(STORE, 'installs.jsonl')
TRIAL_POINTS = 240

# The targets written the first time the page opens, for the games that sit next to this repository. Paths are relative to the root of
# this repository. A target is a packs folder a game reads, the slots it fills, where the runtimes go, and a step to run afterwards.
DEFAULT_TARGETS = {
    'past_life': {'title': 'Past Life', 'repo': '../game-past-life', 'folder': '../game-past-life/data/core',
                  'slots': {'body': {'kind': 'sim', 'source': 'traveler_stay'}},
                  'runtimes': {'sim': '../game-past-life/vendor/lm_sim'}, 'post': []},
    'care_for_you': {'title': 'Care for You', 'repo': '../game-care-for-you', 'folder': '../game-care-for-you/frontend/packs',
                     'slots': {'diabetes': {'kind': 'sim', 'source': 'diabetes_care'}},
                     'runtimes': {'sim': '../game-care-for-you/frontend/src/backend/lm_sim', 'opt': '../game-care-for-you/frontend/src/opt/lm_opt'},
                     'post': ['node', 'tools/build_packs.js']},
}


def open_library(models_dir, extra_bridge_dirs=()):
    vocab = br.Vocabulary(br.load_yaml(os.path.join(LIBRARY, 'concepts.yaml')))
    return br.Library(models_dir, [os.path.join(LIBRARY, 'bridges'), *extra_bridge_dirs, models_dir], vocab)


def load_system(ref):
    """A system is a path, or the file name of a shipped system without folder."""
    return br.load_yaml(system_path(ref))


def system_path(ref):
    ref = str(ref)
    for p in (ref, os.path.join(SYSTEMS, os.path.basename(ref)), os.path.join(SYSTEMS, os.path.basename(ref) + '.system.yaml')):
        if os.path.isfile(p):
            return p
    raise br.BridgeError([f'system "{ref}" not found'])


def opt_path(ref):
    ref = str(ref)
    for p in (ref, os.path.join(OPTS, os.path.basename(ref)), os.path.join(OPTS, os.path.basename(ref) + '.opt.yaml')):
        if os.path.isfile(p):
            return p
    raise br.BridgeError([f'opt file "{ref}" not found'])


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def lmcore_files(res):
    """The two JSON documents the LM core of the runtime reads: the flat model and the bridge description."""
    sid = res['bridge']['system']
    return {f'{sid}.lm.json': json.dumps(res['model'], ensure_ascii=False, indent=1, default=str),
            f'{sid}.bridge.json': json.dumps(res['bridge'], ensure_ascii=False, indent=2)}


def write_composed(res, out):
    sid = res['bridge']['system']
    write(os.path.join(out, f'{sid}.lm.yaml'), br.dump_yaml(res['model']))
    write(os.path.join(out, f'{sid}.bridge.yaml'), br.dump_yaml(res['bridge']))
    write(os.path.join(out, f'{sid}.bridge.json'), json.dumps(res['bridge'], ensure_ascii=False, indent=2))
    write(os.path.join(out, f'{sid}.report.yaml'), br.dump_yaml(res['report']))


def catalog():
    """The systems and opt files shipped with the plugin, with what their headers say."""
    out = {'systems': [], 'opts': []}
    for folder, suffix, key in ((SYSTEMS, '.system.yaml', 'systems'), (OPTS, '.opt.yaml', 'opts')):
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if not f.endswith(suffix):
                continue
            d = br.load_yaml(os.path.join(folder, f)) or {}
            out[key].append({'file': f, 'id': d.get('id'), 'version': int(d.get('version', 1)), 'purpose': str(d.get('purpose', '')).strip(),
                             'signature': d.get('signature') or d.get('id'), 'kind': d.get('kind', 'sim') if key == 'opts' else 'sim',
                             'for_sim': d.get('for_sim')})
    return out


# ---------------------------------------------------------------- targets

def resolve(rel):
    return os.path.normpath(rel if os.path.isabs(rel) else os.path.join(ROOT, rel))


def read_targets():
    if os.path.isfile(TARGETS):
        return br.load_yaml(TARGETS) or {'targets_version': 1, 'targets': {}}
    found = {k: v for k, v in DEFAULT_TARGETS.items() if os.path.isdir(resolve(v['repo']))}
    data = {'targets_version': 1, 'targets': found}
    if not SCS_MODE:
        write(TARGETS, br.dump_yaml(data))
    return data


def target_state(t):
    """What is in a target now: its slots.json, and whether each runtime copy is intact and current."""
    folder = resolve(t['folder'])
    state = {'folder': folder, 'exists': os.path.isdir(folder), 'slots_now': pk.read_slots(folder).get('slots', {}), 'runtimes': {}}
    for pkg, rel in (t.get('runtimes') or {}).items():
        p = resolve(rel)
        if os.path.isdir(p) and vendor.read_stamp(p):
            code, lines = vendor.check(p)
            state['runtimes'][pkg] = {'path': p, 'ok': code == 0, 'note': ' '.join(lines)}
        else:
            state['runtimes'][pkg] = {'path': p, 'ok': False, 'note': 'not copied yet'}
    return state


def record(entry):
    os.makedirs(STORE, exist_ok=True)
    with open(RECORD, 'a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')


def read_record(n=50):
    if not os.path.isfile(RECORD):
        return []
    with open(RECORD, encoding='utf-8') as f:
        lines = [l for l in f if l.strip()]
    return [json.loads(l) for l in lines[-n:]][::-1]


def make_pack(kind, source, lib, out_root=STORE, run_checks=True):
    if kind == 'opt':
        return pk.build_opt(opt_path(source), out_root)
    return pk.build_sim(system_path(source), lib, out_root, run_checks)


def install_target(tid, lib, only=None):
    """Makes the pack of every slot of a target, installs it, copies the runtimes and runs the post step. Returns a log."""
    data = read_targets()
    t = (data.get('targets') or {}).get(tid)
    if not t:
        raise pk.PackError([f'unknown target "{tid}"'])
    folder = resolve(t['folder'])
    log, packs = [], {}
    for slot, s in (t.get('slots') or {}).items():
        if only and slot not in only:
            continue
        head = make_pack(s.get('kind', 'sim'), s['source'], lib)
        pk.install(os.path.join(STORE, head['pack_id']), folder, slot)
        packs[slot] = head['pack_id']
        log.append(f'{slot}: {head["pack_id"]} {head["status"]}, ' + ', '.join(f'{c["name"]} {c["result"]}' for c in head['checks']))
    for pkg, rel in (t.get('runtimes') or {}).items():
        st = vendor.copy(resolve(rel), pkg)
        log.append(f'runtime {pkg}: {st["runtime_version"]}, {len(st["files"])} files into {rel}')
    if t.get('post'):
        p = subprocess.run(t['post'], cwd=resolve(t.get('repo', t['folder'])), capture_output=True, text=True, encoding='utf-8', errors='replace')
        log.append(f'post {" ".join(t["post"])}: exit {p.returncode} ' + (p.stdout + p.stderr).strip()[-300:])
        if p.returncode != 0:
            raise pk.PackError(log)
    entry = {'at': datetime.datetime.now().isoformat(timespec='seconds'), 'target': tid, 'packs': packs, 'log': log}
    record(entry)
    return entry


# ---------------------------------------------------------------- plugin

class GameBridge:
    def __init__(self, context):
        self.ctx = context

    def _lib(self):
        return open_library(self.ctx.models_directory)

    @staticmethod
    def _refuse_in_scs():
        if SCS_MODE:
            return {'success': False, 'error': 'this deployment does not write files; download a pack instead'}
        return None

    def endpoint_concepts(self, inputs):
        lib = self._lib()
        try:
            probs = br.check_library(lib)
            files = {k: b.get('_file', '') for k, b in lib.bridges().items()}
        except br.BridgeError as e:
            return {'success': False, 'error': 'bridge files cannot be read', 'problems': e.problems}
        return {'success': True, 'concepts': lib.vocab.concepts, 'bridges': sorted(files), 'problems': probs}

    def endpoint_systems(self, inputs):
        c = catalog()
        return {'success': True, 'systems': [s['file'] for s in c['systems']], 'catalog': c, 'scs_mode': bool(SCS_MODE)}

    def endpoint_compose(self, inputs):
        try:
            res = br.compose_system(load_system(str(inputs.get('system', ''))), self._lib())
        except br.BridgeError as e:
            return {'success': False, 'error': 'composition failed', 'problems': e.problems}
        return {'success': True, 'model_yaml': br.dump_yaml(res['model']), 'bridge': res['bridge'], 'report': res['report']}

    def endpoint_describe(self, inputs):
        if inputs.get('kind') == 'opt':
            try:
                spec = br.load_yaml(opt_path(inputs.get('source', '')))
            except br.BridgeError as e:
                return {'success': False, 'error': 'not found', 'problems': e.problems}
            return {'success': True, 'kind': 'opt', 'spec': spec, 'problems': pk.opt_problems(spec)}
        try:
            path = system_path(inputs.get('source', ''))
            system = br.load_yaml(path)
            res = br.compose_system(system, self._lib())
        except br.BridgeError as e:
            return {'success': False, 'error': 'composition failed', 'problems': e.problems}
        b, rep = res['bridge'], res['report']
        lib = self._lib()
        members = []
        for key, prefix in rep.get('members', {}).items():
            mp = lib.model_path(key)
            conf = br._rating_score(br.load_yaml(mp) or {}, 'confidence') if mp else None
            members.append({'model': key, 'prefix': prefix, 'confidence': conf})
        return {'success': True, 'kind': 'sim', 'id': system.get('id'), 'version': int(system.get('version', 1)), 'purpose': system.get('purpose', ''),
                'signature': system.get('signature') or system.get('id'), 'step_minutes': b.get('step_minutes'),
                'readouts': list(b.get('readouts', {})), 'rates': list(b.get('rates', {})),
                'handles': pk.handle_info(b, res['model']), 'context': list(b.get('context', {})),
                'members': members, 'wires': len(b.get('wires', []) or []), 'warnings': rep.get('warnings', []), 'counts': rep.get('counts', {})}

    def endpoint_trial(self, inputs):
        tmp = tempfile.mkdtemp(prefix='temp_pack_trial_')
        try:
            head = pk.build_sim(system_path(inputs.get('source', '')), self._lib(), tmp, run_checks=False)
            days = max(0.01, min(float(inputs.get('days', 30)), 3650))
            minutes = int(round(days * 1440))
            per = max(head['step_minutes'], int(minutes / TRIAL_POINTS) // head['step_minutes'] * head['step_minutes'] or head['step_minutes'])
            handles = [h for h in (inputs.get('handles') or []) if isinstance(h, dict) and h.get('concept') in head['handles']]
            js = pk.run_js(os.path.join(tmp, head['pack_id']), minutes, per, handles)
            return {'success': True, 'pack_id': head['pack_id'], 'readouts': head['readouts'], 'series': js['series'], 'warnings': js['warnings'][:20]}
        except (br.BridgeError, pk.PackError) as e:
            return {'success': False, 'error': 'trial failed', 'problems': e.problems}
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def endpoint_pack(self, inputs):
        if self._refuse_in_scs():
            return self._refuse_in_scs()
        try:
            head = make_pack(inputs.get('kind', 'sim'), inputs.get('source', ''), self._lib())
        except (br.BridgeError, pk.PackError) as e:
            return {'success': False, 'error': 'the pack was not made', 'problems': e.problems}
        return {'success': True, 'pack': head}

    def endpoint_packs(self, inputs):
        return {'success': True, 'packs': pk.list_packs(STORE), 'record': read_record(), 'store': STORE}

    def endpoint_targets(self, inputs):
        data = read_targets()
        return {'success': True, 'scs_mode': bool(SCS_MODE), 'file': TARGETS,
                'targets': {k: dict(v, state=target_state(v)) for k, v in (data.get('targets') or {}).items()}}

    def endpoint_save_target(self, inputs):
        if self._refuse_in_scs():
            return self._refuse_in_scs()
        tid, slots = str(inputs.get('target', '')), inputs.get('slots')
        data = read_targets()
        if tid not in (data.get('targets') or {}) or not isinstance(slots, dict):
            return {'success': False, 'error': 'unknown target or no slots'}
        clean = {}
        for k, v in slots.items():
            if isinstance(v, dict) and v.get('source') and v.get('kind', 'sim') in ('sim', 'opt'):
                clean[str(k)] = {'kind': v.get('kind', 'sim'), 'source': str(v['source'])}
        data['targets'][tid]['slots'] = clean
        write(TARGETS, br.dump_yaml(data))
        return {'success': True, 'slots': clean}

    def endpoint_install(self, inputs):
        if self._refuse_in_scs():
            return self._refuse_in_scs()
        try:
            entry = install_target(str(inputs.get('target', '')), self._lib(), inputs.get('slots'))
        except (br.BridgeError, pk.PackError, SystemExit) as e:
            return {'success': False, 'error': 'install failed', 'problems': getattr(e, 'problems', [str(e)])}
        return {'success': True, 'install': entry}

    def endpoint_download(self, inputs):
        pid = str(inputs.get('pack_id', ''))
        folder = os.path.join(STORE, pid)
        if '/' in pid or '\\' in pid or '..' in pid or not os.path.isfile(os.path.join(folder, 'pack.json')):
            if SCS_MODE and inputs.get('source'):
                tmp = tempfile.mkdtemp(prefix='temp_pack_download_')
                try:
                    head = make_pack(inputs.get('kind', 'sim'), inputs['source'], self._lib(), tmp)
                    name, data = pk.zip_pack(os.path.join(tmp, head['pack_id']))
                    return {'success': True, 'filename': name, 'zip_base64': data}
                except (br.BridgeError, pk.PackError) as e:
                    return {'success': False, 'error': 'the pack was not made', 'problems': e.problems}
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            return {'success': False, 'error': f'no pack {pid} in the store'}
        name, data = pk.zip_pack(folder)
        return {'success': True, 'filename': name, 'zip_base64': data}

    def endpoint_upload(self, inputs):
        if self._refuse_in_scs():
            return self._refuse_in_scs()
        try:
            head = pk.unzip_pack(str(inputs.get('zip_base64', '')), STORE)
        except (pk.PackError, ValueError, OSError) as e:
            return {'success': False, 'error': 'the upload is not a valid pack', 'problems': getattr(e, 'problems', [str(e)])}
        return {'success': True, 'pack': head}

    def endpoint_export(self, inputs):
        target = str(inputs.get('target', 'lm'))
        try:
            res = br.compose_system(load_system(str(inputs.get('system', ''))), self._lib())
            if target == 'lm':
                return {'success': True, 'model_yaml': br.dump_yaml(res['model']), 'bridge': res['bridge'], 'report': res['report']}
            if target == 'lmcore':
                return {'success': True, 'files': lmcore_files(res), 'report': res['report']}
            if target == 'care':
                recipe = br.load_yaml(str(inputs['recipe'])) if os.path.isfile(str(inputs.get('recipe', ''))) else inputs.get('recipe_data')
                if not recipe:
                    raise br.BridgeError(['a care export needs recipe (a file path) or recipe_data'])
                out = tg.to_care(res['model'], res['bridge'], recipe)
                return {'success': True, 'model_yaml': br.dump_yaml(out['model']), 'condition_yaml': br.dump_yaml(out['condition']) if out['condition'] else None,
                        'report': out['report']}
            if target == 'past':
                frag = tg.to_past(res['model'], res['bridge'], str(inputs.get('instance', 'traveler')), float(inputs.get('step_days', 0.25)))
                return {'success': True, 'fragment_yaml': br.dump_yaml({k: frag[k] for k in ('variables', 'equations')}), 'bridge': frag['bridge'],
                        'notes': frag['notes']}
            raise br.BridgeError([f'unknown target "{target}"'])
        except br.BridgeError as e:
            return {'success': False, 'error': 'export failed', 'problems': e.problems}

    def run(self, inputs):
        return self.endpoint_systems(inputs)


def main(argv=None):
    ap = argparse.ArgumentParser(description='Game bridge: concepts, systems, packs and exports for games.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('check', 'compose', 'export', 'pack', 'install'):
        p = sub.add_parser(name)
        p.add_argument('--models', required=True, help='the LM models directory')
        p.add_argument('--bridges', action='append', default=[], help='extra folders with *.bridge.yaml files')
        if name in ('compose', 'export'):
            p.add_argument('--out', default='game_bridge_out')
        if name == 'pack':
            p.add_argument('--out', default=STORE, help='the folder the pack folder is written into')
            p.add_argument('--no-checks', action='store_true', help='skip the run and parity checks')
            p.add_argument('source', help='a system file or an opt file')
        if name == 'install':
            p.add_argument('target', help='a target of output/packs/targets.yaml')
        if name == 'export':
            p.add_argument('target', choices=['lm', 'lmcore', 'care', 'past'])
            p.add_argument('--recipe', help='care: a care_export recipe file')
            p.add_argument('--instance', default='traveler', help='past: name prefix of the variables')
            p.add_argument('--step-days', type=float, default=0.25, help='past: the step of the era file, in days')
            p.add_argument('--era', help='past: an era file to merge the fragment into, written as <out>/<name>')
        if name in ('compose', 'export'):
            p.add_argument('system', help='a system file')
    args = ap.parse_args(argv)
    try:
        lib = open_library(args.models, args.bridges)
        if args.cmd == 'check':
            probs = br.check_library(lib)
            for k, ps in probs.items():
                for p in ps:
                    print('  -', p)
            print(f'{len(lib.bridges())} bridge file(s), {sum(len(v) for v in probs.values())} problem(s)')
            return 1 if probs else 0
        if args.cmd == 'pack':
            kind = 'opt' if args.source.endswith('.opt.yaml') else 'sim'
            head = pk.build_opt(args.source, args.out) if kind == 'opt' else pk.build_sim(args.source, lib, args.out, not args.no_checks)
            print('wrote', os.path.join(args.out, head['pack_id']), head['status'])
            for c in head['checks']:
                print(f'  {c["name"]}: {c["result"]}, {c["detail"]}')
            return 0
        if args.cmd == 'install':
            entry = install_target(args.target, lib)
            print('\n'.join(entry['log']))
            return 0
        res = br.compose_system(load_system(args.system), lib)
        if args.cmd == 'compose' or args.target == 'lm':
            write_composed(res, args.out)
            print('wrote', os.path.join(args.out, res['bridge']['system'] + '.lm.yaml'), res['report']['counts'])
        elif args.target == 'lmcore':
            for name, text in lmcore_files(res).items():
                write(os.path.join(args.out, name), text)
            print('wrote', ', '.join(lmcore_files(res)), 'for the LM core of the runtime', res['report']['counts'])
        elif args.target == 'care':
            if not args.recipe:
                raise br.BridgeError(['export care needs --recipe'])
            out = tg.to_care(res['model'], res['bridge'], br.load_yaml(args.recipe))
            write(os.path.join(args.out, 'templates', 'lm', 'models', out['report']['model_name'] + '.yaml'), br.dump_yaml(out['model']))
            if out['condition']:
                write(os.path.join(args.out, 'templates', 'conditions', out['report']['condition'] + '.yaml'), br.dump_yaml(out['condition']))
            print('wrote Care model', out['report']['model_name'], out['report']['counts'])
            for w in out['report']['warnings']:
                print('  warning:', w)
        else:
            frag = tg.to_past(res['model'], res['bridge'], args.instance, args.step_days)
            write(os.path.join(args.out, f'{res["bridge"]["system"]}.past_fragment.yaml'), br.dump_yaml({k: frag[k] for k in ('variables', 'equations')}))
            write(os.path.join(args.out, f'{res["bridge"]["system"]}.past_bridge.json'), json.dumps(frag['bridge'], ensure_ascii=False, indent=2))
            if args.era:
                era = tg.merge_into_era(br.load_yaml(args.era), frag)
                write(os.path.join(args.out, os.path.basename(args.era)), br.dump_yaml(era))
            for n in frag['notes']:
                print('  note:', n)
            print('wrote fragment for The Past Is Yet to Come', len(frag['variables']), 'variables', len(frag['equations']), 'equations')
        for w in res['report']['warnings']:
            print('  warning:', w)
        return 0
    except (br.BridgeError, pk.PackError) as e:
        print('Failed:')
        for p in e.problems:
            print('  -', p)
        return 1


if __name__ == '__main__':
    sys.exit(main())
