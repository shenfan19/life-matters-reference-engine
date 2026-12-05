"""Packs: the one way LM leaves the engine. A pack is a folder a game, a page or a colleague reads without the model library.

    sim pack   pack.json, model.json, bridge.json, report.yaml, README.md: a composed system for the cores of the sim contract
    opt pack   pack.json, opt.json, report.yaml, README.md: a decider for the opt contract

A pack is made from a system file (sim) or an opt file (opt). Its id is the id of the source with its version, `diabetes_care@1`.
pack.json carries the versions of the runtime it needs, the hashes of every source it came from, the checks it passed and a digest
of its content that does not depend on when it was built.

A packs folder is what a game reads: pack folders side by side and slots.json, which names the pack of every slot.

    <folder>/slots.json          {"slots_version": 1, "slots": {"body": "traveler_stay@1"}}
    <folder>/traveler_stay@1/    a pack

`install` copies a pack into such a folder and points a slot at it; a game reads the folder and nothing else.
"""
import base64
import datetime
import hashlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import zipfile

import bridge as br

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RUNTIME = os.path.join(HERE, 'runtime')
PACK_CHECK = os.path.join(HERE, 'tools', 'pack_check.mjs')
PACK_VERSION = 1
SLOTS_VERSION = 1
OPT_KINDS = ('rule', 'random', 'rollout', 'table')
CONTENT = {'sim': ('model.json', 'bridge.json', 'report.yaml', 'README.md'), 'opt': ('opt.json', 'report.yaml', 'README.md')}
PARITY = {'relative': 1e-6, 'absolute': 1e-9}


class PackError(Exception):
    def __init__(self, problems):
        super().__init__('; '.join(problems))
        self.problems = problems


def runtime_version(package):
    with open(os.path.join(RUNTIME, package, 'version.json'), encoding='utf-8') as f:
        return json.load(f)


def sha(text):
    return hashlib.sha256(text.encode('utf-8') if isinstance(text, str) else text).hexdigest()


def file_sha(path):
    with open(path, 'rb') as f:
        return sha(f.read())


def to_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False, default=str) + '\n'


def digest_of(files, head):
    """The digest of a pack: every content file and pack.json without built_at and digest."""
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(f'{name}:{sha(files[name])}\n'.encode())
    h.update(json.dumps({k: v for k, v in head.items() if k not in ('built_at', 'digest')}, sort_keys=True, default=str).encode())
    return h.hexdigest()


def node():
    return shutil.which('node')


# ---------------------------------------------------------------- checks

def run_js(pack_dir, minutes, per=None, handles=None):
    """Runs tools/pack_check.mjs on a pack folder; returns its JSON, or raises PackError."""
    exe = node()
    if not exe:
        raise PackError(['node was not found, so the JavaScript core cannot be run'])
    args = [exe, PACK_CHECK, pack_dir, str(minutes)] + ([str(per)] if per or handles else []) + ([json.dumps(handles)] if handles else [])
    p = subprocess.run(args, capture_output=True, text=True, encoding='utf-8')
    if p.returncode != 0:
        raise PackError(['the JavaScript core failed: ' + (p.stderr or p.stdout).strip()[-400:]])
    return json.loads(p.stdout)


def engine_final(model, minutes):
    """Runs the flat model in the LM Reference Engine with its own plans for the given minutes; the variables after the last step.
    Returns None when the engine cannot be imported here."""
    try:
        import sys
        for p in (os.path.join(ROOT, 'reference_engine'), ROOT):
            if p not in sys.path:
                sys.path.insert(0, p)
        from src.reference_engine import ReferenceEngine
        from src.solver import get_solver
        from src.schedule_runner import precompute_sustained_divisors
    except Exception:
        return None
    tmp = tempfile.mkdtemp(prefix='temp_pack_parity_')
    try:
        name = 'pack_parity'
        with open(os.path.join(tmp, name + '.yaml'), 'w', encoding='utf-8') as f:
            f.write(br.dump_yaml(model))
        eng = ReferenceEngine(tmp)
        if not eng.load_models([name]):
            raise PackError(['the engine could not load the flat model'])
        m = eng.current_model
        step = m.simulator['step_size']
        n = int(round(minutes * 60 / step))        # the engine's step is in seconds
        schedules = precompute_sustained_divisors(list(m.schedule_entries), step)
        rows, _, _ = get_solver().advance(m, schedules, step, n, 0, 0.0, list(m.variables), m.simulator.get('start_date', ''))
        return {k: v for k, v in rows[-1].items() if k not in ('step', 'time')}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def check_minutes(step_minutes):
    """The span of the export checks: a day, and at least thirty steps of the pack."""
    return max(1440, 30 * step_minutes)


def sim_checks(pack_dir, model, step_minutes):
    checks = [{'name': 'compose', 'result': 'pass', 'detail': 'models chosen and wired'}]
    minutes = check_minutes(step_minutes)
    try:
        js = run_js(pack_dir, minutes)
        bad = [c for s in js['series'] for c, x in s['readouts'].items() if not isinstance(x, (int, float)) or not 0 <= x <= 1]
        checks.append({'name': 'runs', 'result': 'fail' if bad else 'pass',
                       'detail': f'{minutes} minutes on the JavaScript core' + (f', readouts out of 0..1: {sorted(set(bad))}' if bad else '')})
    except PackError as e:
        checks.append({'name': 'runs', 'result': 'fail', 'detail': e.problems[0]})
        js = None
    want = engine_final(model, minutes) if js else None
    if js is None or want is None:
        checks.append({'name': 'parity', 'result': 'skipped', 'detail': 'the engine or the JavaScript core is not available here'})
    else:
        worst, where, n = 0.0, '', 0
        for k, w in want.items():
            if js['types'].get(k) in (None, 'input') or not isinstance(w, (int, float)):
                continue
            g = js['variables'].get(k)
            if not isinstance(g, (int, float)):
                continue
            n += 1
            d = abs(g - w) / (abs(w) + PARITY['absolute'])
            if abs(g - w) > PARITY['absolute'] + PARITY['relative'] * abs(w) and d > worst:
                worst, where = d, k
        checks.append({'name': 'parity', 'result': 'fail' if where else ('pass' if n else 'skipped'),
                       'detail': f'JavaScript core against the engine over {minutes} minutes, {n} variables' + (f', {where} differs by {worst:.2e}' if where else f', within {PARITY["relative"]:g}')})
    checks.append({'name': 'anchors', 'result': 'skipped', 'detail': 'the system names no acceptance scenario'})
    return checks


# ---------------------------------------------------------------- sources

def system_meta(system, path):
    sid = system.get('id')
    if not sid:
        raise PackError([f'{path}: a system needs an id'])
    return {'id': sid, 'version': int(system.get('version', 1)), 'purpose': str(system.get('purpose', '')).strip(),
            'signature': system.get('signature') or sid}


def sources_of(report, lib, system_path):
    out = [{'path': os.path.relpath(system_path, ROOT).replace('\\', '/') if system_path.startswith(ROOT) else os.path.basename(system_path),
            'sha256': file_sha(system_path)}]
    bridges = lib.bridges()
    for key in report.get('members', {}):
        mp = os.path.join(lib.models_dir, key + '.yaml')
        if os.path.isfile(mp):
            out.append({'path': 'models/' + key + '.yaml', 'sha256': file_sha(mp)})
        bf = (bridges.get(key) or {}).get('_file')
        if bf and os.path.isfile(bf):
            out.append({'path': os.path.basename(bf), 'sha256': file_sha(bf)})
    return out


def handle_info(bridge_desc, model):
    """What a game needs to write a handle: its mode, the variables it feeds, and the unit and declared value of the first of them.
    The declared value is the reference: what the variable holds when nobody writes it, per internal step for a total."""
    out = {}
    for c, names in (bridge_desc.get('handles') or {}).items():
        v = (model.get('variables') or {}).get(names[0], {}) if names else {}
        out[c] = {'mode': (bridge_desc.get('modes') or {}).get(c), 'vars': list(names), 'unit': v.get('unit'), 'reference': v.get('value')}
    return out


def readme(head, extra):
    lines = [f'# {head["pack_id"]}', '', head.get('purpose') or '', '',
             f'A {head["kind"]} pack of Life Matters, made by the game bridge plugin of the LM Reference Engine. Do not edit these files: make the pack again.', '']
    lines += extra
    lines += ['', f'Needs the {head["kind"]} runtime {head["versions"]["runtime"]} with contract {head["versions"]["contract"]}.', '']
    return '\n'.join(lines)


# ---------------------------------------------------------------- build

def build_sim(system_path, lib, out_root, run_checks=True):
    """Composes a system and writes its sim pack under out_root. Returns pack.json as a dict."""
    system = br.load_yaml(system_path)
    meta = system_meta(system, system_path)
    try:
        res = br.compose_system(system, lib)
    except br.BridgeError as e:
        raise PackError(['composition failed'] + e.problems)
    b = res['bridge']
    v = runtime_version('sim')
    head = {'pack_version': PACK_VERSION, 'pack_id': f'{meta["id"]}@{meta["version"]}', 'kind': 'sim', 'system': meta['id'],
            'system_version': meta['version'], 'signature': meta['signature'], 'purpose': meta['purpose'],
            'readouts': list(b.get('readouts', {})), 'rates': list(b.get('rates', {})),
            'handles': handle_info(b, res['model']), 'context': list(b.get('context', {})),
            'step_minutes': b.get('step_minutes'), 'core': 'lm',
            'versions': {'package': v['package'], 'runtime': v['runtime_version'], 'contract': v['contract_version'], 'vocabulary': v['vocabulary_version']},
            'sources': sources_of(res['report'], lib, system_path), 'members': len(res['report'].get('members', {})),
            'warnings': list(res['report'].get('warnings', []))}
    extra = [f'Readouts: {", ".join(head["readouts"]) or "none"}',
             'Handles: ' + (', '.join(f'{c} ({h["mode"]}, {h["unit"]}, reference {h["reference"]})' for c, h in head['handles'].items()) or 'none'),
             f'Step: {head["step_minutes"]} minutes, {head["members"]} member models']
    files = {'model.json': to_json(res['model']), 'bridge.json': to_json(b), 'report.yaml': br.dump_yaml(res['report']), 'README.md': readme(head, extra)}
    return write_pack(out_root, head, files, lambda d: sim_checks(d, res['model'], head['step_minutes']) if run_checks else
                      [{'name': 'compose', 'result': 'pass', 'detail': 'models chosen and wired'}])


def opt_problems(spec):
    k = spec.get('kind')
    if k not in OPT_KINDS:
        return [f'kind must be one of {", ".join(OPT_KINDS)}']
    need = {'rule': ['rule'], 'rollout': ['objective', 'horizon_minutes', 'max_evaluations'], 'table': ['bins', 'table'], 'random': []}[k]
    return [f'a {k} decider needs {n}' for n in need if n not in spec]


def build_opt(opt_path, out_root):
    """Writes the opt pack of an opt file under out_root. Returns pack.json as a dict."""
    spec = br.load_yaml(opt_path) or {}
    if not spec.get('id'):
        raise PackError([f'{opt_path}: an opt file needs an id'])
    config = {k: v for k, v in spec.items() if k not in ('id', 'version', 'purpose', 'signature', 'opt_version')}
    probs = opt_problems(config)
    if probs:
        raise PackError(probs)
    v = runtime_version('opt')
    head = {'pack_version': PACK_VERSION, 'pack_id': f'{spec["id"]}@{int(spec.get("version", 1))}', 'kind': 'opt', 'opt': spec['id'],
            'opt_version': int(spec.get('version', 1)), 'opt_kind': config['kind'], 'signature': spec.get('signature') or spec['id'],
            'purpose': str(spec.get('purpose', '')).strip(), 'reads': config.get('reads', []), 'features': config.get('features', []),
            'handles': config.get('handles', {}), 'actions': config.get('actions', []), 'for_sim': config.get('for_sim'),
            'versions': {'package': v['package'], 'runtime': v['runtime_version'], 'contract': v['contract_version']},
            'sources': [{'path': os.path.basename(opt_path), 'sha256': file_sha(opt_path)}], 'warnings': []}
    files = {'opt.json': to_json(config), 'report.yaml': br.dump_yaml({'opt': spec['id'], 'kind': config['kind']}),
             'README.md': readme(head, [f'Decider: {config["kind"]}' + (f', rule {config["rule"]}' if config.get('rule') else '')])}
    return write_pack(out_root, head, files, lambda d: [{'name': 'form', 'result': 'pass', 'detail': f'a valid {config["kind"]} decider'}])


def write_pack(out_root, head, files, checks_of):
    folder = os.path.join(out_root, head['pack_id'])
    tmp = folder + '.tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for name, text in files.items():
        with open(os.path.join(tmp, name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    with open(os.path.join(tmp, 'pack.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(to_json(head))
    checks = checks_of(tmp)
    head['checks'] = checks
    failed = [c['name'] for c in checks if c['result'] == 'fail']
    head['status'] = 'failed' if failed else ('verified' if all(c['result'] == 'pass' for c in checks if c['name'] != 'anchors') else 'draft')
    head['digest'] = digest_of(files, head)
    head['built_at'] = datetime.datetime.now().isoformat(timespec='seconds')
    with open(os.path.join(tmp, 'pack.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(to_json(head))
    if failed:
        shutil.rmtree(tmp, ignore_errors=True)
        raise PackError([f'check {c["name"]} failed: {c["detail"]}' for c in checks if c['result'] == 'fail'])
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(tmp, folder)
    return head


# ---------------------------------------------------------------- read, verify, install

def read_pack(folder):
    with open(os.path.join(folder, 'pack.json'), encoding='utf-8') as f:
        head = json.load(f)
    files = {}
    for name in CONTENT.get(head.get('kind'), ()):
        p = os.path.join(folder, name)
        if not os.path.isfile(p):
            raise PackError([f'{head.get("pack_id")}: {name} is missing'])
        with open(p, encoding='utf-8') as f:
            files[name] = f.read()
    return head, files


def verify(folder):
    """Problems of a pack folder: a missing file or a digest that does not match its content."""
    try:
        head, files = read_pack(folder)
    except (OSError, ValueError, PackError) as e:
        return [str(e)]
    return [] if digest_of(files, head) == head.get('digest') else [f'{head.get("pack_id")}: the content does not match the digest of pack.json']


def list_packs(root):
    out = []
    if os.path.isdir(root):
        for name in sorted(os.listdir(root)):
            p = os.path.join(root, name, 'pack.json')
            if os.path.isfile(p):
                with open(p, encoding='utf-8') as f:
                    out.append(json.load(f))
    return out


def read_slots(folder):
    p = os.path.join(folder, 'slots.json')
    if not os.path.isfile(p):
        return {'slots_version': SLOTS_VERSION, 'slots': {}}
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def install(pack_folder, target, slot, prune=True):
    """Copies a pack into a packs folder and points the slot at it. With prune, a pack in the folder that no slot names any more is
    removed. Returns the new slots.json."""
    probs = verify(pack_folder)
    if probs:
        raise PackError(probs)
    head, _ = read_pack(pack_folder)
    os.makedirs(target, exist_ok=True)
    dst = os.path.join(target, head['pack_id'])
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(pack_folder, dst)
    slots = read_slots(target)
    slots['slots_version'] = SLOTS_VERSION
    slots.setdefault('slots', {})[slot] = head['pack_id']
    with open(os.path.join(target, 'slots.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(slots, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    if prune:
        keep = set(slots['slots'].values())
        for name in os.listdir(target):
            p = os.path.join(target, name)
            if name not in keep and os.path.isfile(os.path.join(p, 'pack.json')):
                shutil.rmtree(p, ignore_errors=True)
    return slots


def zip_pack(folder):
    """The pack as a zip, base64, for a download."""
    head, _ = read_pack(folder)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(folder)):
            z.write(os.path.join(folder, name), f'{head["pack_id"]}/{name}')
    return head['pack_id'] + '.zip', base64.b64encode(buf.getvalue()).decode()


def unzip_pack(data_b64, store):
    """Reads a zipped pack into the store after checking its digest. Returns pack.json."""
    tmp = tempfile.mkdtemp(prefix='temp_pack_upload_')
    try:
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(data_b64))) as z:
            for n in z.namelist():
                if n.startswith('/') or '..' in n.split('/'):
                    raise PackError([f'the zip holds an unsafe path: {n}'])
            z.extractall(tmp)
        tops = [d for d in os.listdir(tmp) if os.path.isfile(os.path.join(tmp, d, 'pack.json'))]
        folder = os.path.join(tmp, tops[0]) if len(tops) == 1 else tmp
        probs = verify(folder)
        if probs:
            raise PackError(probs)
        head, _ = read_pack(folder)
        dst = os.path.join(store, head['pack_id'])
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(folder, dst)
        return head
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
