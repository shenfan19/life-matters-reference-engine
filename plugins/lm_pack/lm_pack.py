"""lm_pack: makes the packs through which LM reaches a game, and installs them with the runtime into the lm folder of the game.

A game keeps one folder, lm/, with one file written by hand, deploy.yaml, naming for every slot the LM file of the library it needs.
Everything else in the folder is written here:

    lm/deploy.yaml                 by hand: slots, each a sim pack (with its people) or an opt pack, by library path
    lm/slots.json                  slot -> pack id
    lm/packs/<pack id>/            pack.json, model.json, people.json (sim); pack.json, opt.json (opt); report.yaml
    lm/runtime/sim/                lm-sim, the code that runs sim packs, with RUNTIME_STAMP.json
    lm/runtime/opt/                lm-opt, the code that runs opt packs, copied only when a slot holds an opt pack
    lm/packs/facts/                points of models/history/points and cells of the world grid named under facts (ADR 0180)

The packs come from LM files as they are. A sim pack is a system file of the library with its imports merged by the loader of the
engine; its inputs are the variables of type input, its outputs the simulation.output_variables. A person file that imports the system
becomes an entry of people.json: the values it changes and its seed. An opt pack is the optimization block of an LM file: its objectives
and constraints, and its decision regimens as a grid of values. The same file therefore drives the optimizer of the engine offline and a
decider in a game. The facts pack holds the points and the grid cells a game names under facts, each an LM point model: a point with its
imports merged, a cell exported from the world grid by the history plugin of the engine.

    python plugins/lm_pack/lm_pack.py deploy <game lm folder>          make the packs deploy.yaml asks for and install them
    python plugins/lm_pack/lm_pack.py build <library path> [--people <path> ...] [--opt] [--out <folder>]
    python plugins/lm_pack/lm_pack.py check <game lm folder>           verify the installed runtime against its stamps
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
HISTORY = os.path.join(os.path.dirname(HERE), 'history')
FACTS = 'facts'
ROOT = os.path.dirname(os.path.dirname(HERE))
RUNTIME = os.path.join(HERE, 'runtime')
PACK_CHECK = os.path.join(HERE, 'tools', 'pack_check.mjs')
STORE = os.path.join(ROOT, 'output', 'packs')
PACK_VERSION = 2
STAMP = 'RUNTIME_STAMP.json'
UNIT_MINUTES = {'second': 1 / 60, 'minute': 1, 'hour': 60, 'day': 1440, 'week': 10080,
                'month': 43200, 'year': 525600}
PARITY = {'relative': 1e-6, 'absolute': 1e-9}
GRID = 3
MAX_EVALUATIONS = 64
for p in (os.path.join(ROOT, 'reference_engine'), ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)


class PackError(Exception):
    def __init__(self, problems):
        super().__init__('; '.join(problems))
        self.problems = problems


def models_dir():
    from src.paths import MODELS_DIR
    return str(MODELS_DIR)


def sha(data):
    return hashlib.sha256(data.encode('utf-8') if isinstance(data, str) else data).hexdigest()


def to_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1, default=str) + '\n'


def runtime_version(package):
    with open(os.path.join(RUNTIME, package, 'version.json'), encoding='utf-8') as f:
        return json.load(f)


# ---------------------------------------------------------------- reading the library

def flatten(rel, lib=None):
    """The LM file at `rel` (a path from the library root, without .yaml) with its imports merged by the loader of the engine, and the
    list of library files it was made from."""
    from src.model_structure import ModelStructure
    lib = lib or models_dir()
    path = os.path.join(lib, rel.replace('/', os.sep) + '.yaml')
    if not os.path.isfile(path):
        raise PackError([f'{rel} is not a file of the library {lib}'])
    data = ModelStructure(lib)._load_model_data(path, rel)
    files = [rel] + [x for x in (data.get('_sources') or {}).get('imports', []) if x != rel]
    sources = []
    for f in files:
        full = os.path.join(lib, f.replace('/', os.sep) + '.yaml')
        with open(full, 'rb') as fh:
            sources.append({'path': f, 'sha256': sha(fh.read())})
    return data, sources


def model_of(flat):
    """The flat model a sim pack carries: the merged file without imports, sources and the optimization block, which an opt pack carries."""
    out = {k: v for k, v in flat.items() if k not in ('_sources', 'imports', 'optimization')}
    meta = dict(out.get('metadata') or {})
    meta['generated_by'] = 'lm_pack'
    out['metadata'] = meta
    return out


def step_minutes(sim):
    s = sim.get('step_size') or {}
    unit = str(s.get('unit', 'minute')).lower().rstrip('s')
    if unit not in UNIT_MINUTES:
        raise PackError([f'step_size unit {unit} is not one of {", ".join(UNIT_MINUTES)}'])
    return float(s.get('value', 1)) * UNIT_MINUTES[unit]


def regimens_of(flat):
    sim, opt = flat.get('simulation') or {}, flat.get('optimization') or {}
    out = [r for p in sim.get('plans') or [] for r in (p.get('regimens') or [])]
    return out + list((opt.get('startpoint') or {}).get('regimens') or [])


def inputs_of(flat, problems):
    """Every input of the model with its unit, its declared value and how a write is delivered. The delivery is the one the regimens of
    the file give the input (ADR 0132); an input no regimen names is delivered as a total, the default of ADR 0132."""
    deliveries = {}
    for r in regimens_of(flat):
        deliveries.setdefault(r.get('variable'), set()).add(r.get('delivery', 'total'))
    out = {}
    for name, v in (flat.get('variables') or {}).items():
        if (v or {}).get('type') != 'input':
            continue
        d = deliveries.get(name, {'total'})
        if len(d) > 1:
            problems.append(f'the regimens of {name} disagree on its delivery: {sorted(d)}')
        out[name] = {'unit': v.get('unit', ''), 'value': v.get('value', 0), 'delivery': sorted(d)[0]}
        if v.get('description'):
            out[name]['description'] = v['description']
    return out


def outputs_of(flat, problems):
    names = (flat.get('simulation') or {}).get('output_variables') or []
    if not names:
        problems.append('the file names no simulation.output_variables, so a game would have nothing to read')
    out = {}
    for name in names:
        v = (flat.get('variables') or {}).get(name)
        if v is None:
            problems.append(f'output {name} is not a variable of the model')
            continue
        out[name] = {'unit': v.get('unit', '')}
        if v.get('bounds'):
            out[name]['bounds'] = v['bounds']
        if v.get('description'):
            out[name]['description'] = v['description']
    return out


def signature_of(inputs, outputs):
    """What a game can rely on: the names, units and deliveries of the inputs and the names and units of the outputs."""
    face = {'inputs': {k: [v['unit'], v['delivery']] for k, v in sorted(inputs.items())},
            'outputs': {k: v['unit'] for k, v in sorted(outputs.items())}}
    return sha(json.dumps(face, sort_keys=True))[:16]


def pack_id_of(flat, rel, suffix=''):
    meta = flat.get('metadata') or {}
    name = meta.get('name') or rel.rsplit('/', 1)[-1]
    return f"{name}{suffix}@{str(meta.get('version', '1')).split('.')[0]}"


def person_of(system, rel, lib, problems):
    """A person file of the library as an entry of people.json: the values it gives that differ from the system, and its seed. A person
    file changes values only; a person that adds variables or equations needs a system of its own."""
    flat, sources = flatten(rel, lib)
    name = (flat.get('metadata') or {}).get('name') or rel.rsplit('/', 1)[-1]
    sv, pv = system.get('variables') or {}, flat.get('variables') or {}
    extra = sorted(set(pv) - set(sv))
    if extra:
        problems.append(f'person {name} declares variables the system does not have: {extra}')
    if (flat.get('equations') or {}) != (system.get('equations') or {}):
        problems.append(f'person {name} changes equations of the system; a person file changes values only')
    overrides = {k: v.get('value') for k, v in pv.items() if k in sv and v.get('value') != sv[k].get('value')}
    entry = {'overrides': overrides, 'seed': ((flat.get('simulation') or {}).get('mc') or {}).get('seed'), 'source': rel}
    return name, entry, sources


def opt_of(flat, rel, for_sim, grid, problems):
    """The optimization block of an LM file as opt.json of a rollout decider."""
    opt = flat.get('optimization') or {}
    if not opt:
        problems.append(f'{rel} has no optimization block')
        return None
    sim = flat.get('simulation') or {}
    start, end = opt.get('start_date') or sim.get('start_date'), opt.get('end_date') or sim.get('end_date')
    try:
        horizon = (datetime.date.fromisoformat(str(end)) - datetime.date.fromisoformat(str(start))).days * 1440
    except ValueError:
        problems.append('the optimization window needs start_date and end_date')
        horizon = 0
    decisions = []
    for r in (opt.get('startpoint') or {}).get('regimens') or []:
        rng = (r.get('optimize') or {}).get('value')
        if not rng:
            continue
        lo, hi = float(rng[0]), float(rng[1])
        values = [lo + (hi - lo) * i / (grid - 1) for i in range(grid)] if grid > 1 else [(lo + hi) / 2]
        decisions.append({'variable': r['variable'], 'range': [lo, hi], 'values': [round(x, 6) for x in values],
                          'time_start': r.get('time_start'), 'time_end': r.get('time_end'), 'label': r.get('label')})
    if not decisions:
        problems.append('the optimization block has no regimen with optimize.value, so there is nothing to decide')
    objectives = [{k: o[k] for k in ('variable', 'metric', 'direction') if k in o} for o in opt.get('objectives') or []]
    constraints = [{k: c[k] for k in ('variable', 'condition', 'metric') if k in c} for c in opt.get('constraints') or []]
    for o in objectives + constraints:
        if o['variable'] not in (flat.get('variables') or {}):
            problems.append(f"{o['variable']} of the optimization block is not a variable of the model")
    outputs = set((sim.get('output_variables') or []))
    for o in objectives + constraints:
        if o['variable'] not in outputs:
            problems.append(f"{o['variable']} is judged by the optimization block but is not an output, so a game cannot forecast it")
    return {'kind': 'rollout', 'name': pack_id_of(flat, rel, '_opt'), 'for_sim': for_sim, 'objectives': objectives,
            'constraints': constraints, 'decisions': decisions, 'horizon_minutes': horizon, 'max_evaluations': MAX_EVALUATIONS,
            'grid': grid, 'method_offline': opt.get('method')}


# ---------------------------------------------------------------- checks

def node():
    exe = shutil.which('node')
    if not exe:
        raise PackError(['node was not found, so lm-sim cannot be run'])
    return exe


def run_js(*args):
    p = subprocess.run([node(), PACK_CHECK] + [str(a) for a in args], capture_output=True, text=True, encoding='utf-8')
    if p.returncode != 0:
        raise PackError(['lm-sim failed: ' + (p.stderr or p.stdout).strip()[-400:]])
    return json.loads(p.stdout)


def run_engine(model, minutes, overrides=None):
    """Runs the flat model in the LM Reference Engine with its default plan; the variables after the last step."""
    from src.reference_engine import ReferenceEngine
    from src.solver import get_solver
    from src.schedule_runner import precompute_sustained_divisors
    # Imported YAML metadata can contain datetime.date values (for example `updated`).
    # They are metadata strings in a flat runtime model, not JSON numbers or objects.
    data = json.loads(json.dumps(model, default=str))
    for k, x in (overrides or {}).items():
        data['variables'][k]['value'] = x
    tmp = tempfile.mkdtemp(prefix='temp_lm_pack_parity_')
    try:
        with open(os.path.join(tmp, 'parity.yaml'), 'w', encoding='utf-8') as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)
        eng = ReferenceEngine(tmp)
        if not eng.load_models(['parity']):
            raise PackError(['the engine could not load the flat model'])
        m = eng.current_model
        step = m.simulator['step_size']
        n = int(round(minutes * 60 / step))
        schedules = precompute_sustained_divisors(list(m.schedule_entries), step)
        rows, _, _ = get_solver().advance(m, schedules, step, n, 0, 0.0, list(m.variables), m.simulator.get('start_date', ''))
        return {k: v for k, v in rows[-1].items() if k not in ('step', 'time')}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def parity(js, want, label):
    worst, where, n = 0.0, '', 0
    for k, w in want.items():
        if js['types'].get(k) in (None, 'input') or not isinstance(w, (int, float)):
            continue
        g = js['variables'].get(k)
        if not isinstance(g, (int, float)):
            continue
        n += 1
        if abs(g - w) > PARITY['absolute'] + PARITY['relative'] * abs(w):
            d = abs(g - w) / (abs(w) + PARITY['absolute'])
            if d > worst:
                worst, where = d, k
    return {'name': 'parity' + label, 'result': 'fail' if where else ('pass' if n else 'skipped'),
            'detail': f'lm-sim against the engine over a day, {n} variables' + (f', {where} differs by {worst:.2e}' if where else f', within {PARITY["relative"]:g}')}


def sim_checks(pack_dir, model, people):
    with open(os.path.join(pack_dir, 'pack.json'), encoding='utf-8') as f:
        minutes = max(1440.0, 30 * json.load(f)['step_minutes'])
    checks = []
    try:
        js = run_js('sim', pack_dir, minutes)
        bad = [k for s in js['series'] for k, x in s['outputs'].items() if not isinstance(x, (int, float))]
        checks.append({'name': 'runs', 'result': 'fail' if bad or js['warnings'] else 'pass',
                       'detail': f'{minutes:g} minutes on lm-sim' + (f', outputs not numbers: {sorted(set(bad))}' if bad else '') + (f', warnings: {js["warnings"][:3]}' if js['warnings'] else '')})
        checks.append(parity(js, run_engine(model, minutes), ''))
        for name, p in people.items():
            pj = run_js('sim', pack_dir, minutes, name)
            checks.append(parity(pj, run_engine(model, minutes, p['overrides']), f' {name}'))
    except PackError as e:
        checks.append({'name': 'runs', 'result': 'fail', 'detail': e.problems[0]})
    return checks


def opt_checks(sim_dir, opt_dir, spec, person):
    """The decider tries every value of the grid from the start of the first decision window and leaves the body as it was."""
    first = (spec['decisions'] or [{}])[0].get('time_start') or '00:00'
    h, m = (int(x) for x in str(first).split(':'))
    try:
        r = run_js('opt', sim_dir, opt_dir, h * 60 + m, *( [person] if person else []))
    except PackError as e:
        return [{'name': 'decides', 'result': 'fail', 'detail': e.problems[0]}]
    s = (r.get('subjects') or [{}])[0]
    ok = s.get('choice') is not None and r.get('body_unchanged')
    return [{'name': 'decides', 'result': 'pass' if ok else 'fail',
             'detail': f"at {first} on lm-opt, chose {s.get('choice')} among {len(s.get('scores') or {})} candidates; body unchanged: {r.get('body_unchanged')}"}]


# ---------------------------------------------------------------- writing packs

def digest_of(files, head):
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(f'{name}:{sha(files[name])}\n'.encode())
    h.update(json.dumps({k: v for k, v in head.items() if k not in ('built_at', 'digest')}, sort_keys=True, default=str).encode())
    return h.hexdigest()


def write_pack(out_root, head, files, checks):
    folder = os.path.join(out_root, head['pack_id'])
    if os.path.isdir(folder):
        shutil.rmtree(folder)
    os.makedirs(folder)
    for name, text in files.items():
        with open(os.path.join(folder, name), 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    with open(os.path.join(folder, 'pack.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(to_json(head))
    head['checks'] = checks(folder) if checks else []
    head['status'] = 'failed' if any(c['result'] == 'fail' for c in head['checks']) else 'draft'
    report = {'pack_id': head['pack_id'], 'status': head['status'], 'checks': head['checks'], 'sources': head['sources'],
              'note': 'draft: made from library files that have not been reviewed; the checks say only that the pack runs as the engine does.'}
    files['report.yaml'] = yaml.safe_dump(report, allow_unicode=True, sort_keys=False)
    with open(os.path.join(folder, 'report.yaml'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(files['report.yaml'])
    head['digest'] = digest_of(files, head)
    with open(os.path.join(folder, 'pack.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(to_json(head))
    return folder


def build_sim(rel, people_rels=(), out_root=STORE, lib=None, run_checks=True):
    lib = lib or models_dir()
    flat, sources = flatten(rel, lib)
    problems = []
    inputs, outputs = inputs_of(flat, problems), outputs_of(flat, problems)
    sim = flat.get('simulation') or {}
    people, psrc = {}, []
    for p in people_rels:
        name, entry, s = person_of(flat, p, lib, problems)
        people[name] = entry
        psrc += [x for x in s if x not in sources and x not in psrc]
    if problems:
        raise PackError(problems)
    model = model_of(flat)
    v = runtime_version('sim')
    head = {'pack_version': PACK_VERSION, 'pack_id': pack_id_of(flat, rel), 'kind': 'sim', 'source': rel,
            'description': (flat.get('metadata') or {}).get('description'), 'step_minutes': step_minutes(sim),
            'start_date': sim.get('start_date'), 'inputs': inputs, 'outputs': outputs,
            'plans': [p.get('id') for p in sim.get('plans') or []], 'people': sorted(people),
            'signature': signature_of(inputs, outputs), 'parity': PARITY,
            'versions': {'package': v['package'], 'runtime': v['runtime_version'], 'contract': v['contract_version']},
            'sources': sources + psrc, 'built_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
    files = {'model.json': to_json(model), 'people.json': to_json(people)}
    return write_pack(out_root, head, files, (lambda d: sim_checks(d, model, people)) if run_checks else None)


def build_opt(rel, sim_folder, out_root=STORE, lib=None, grid=GRID, run_checks=True):
    lib = lib or models_dir()
    flat, sources = flatten(rel, lib)
    with open(os.path.join(sim_folder, 'pack.json'), encoding='utf-8') as f:
        sim_head = json.load(f)
    problems = []
    spec = opt_of(flat, rel, sim_head['pack_id'], grid, problems)
    for d in (spec or {}).get('decisions', []):
        if d['variable'] not in sim_head['inputs']:
            problems.append(f"decision {d['variable']} is not an input of {sim_head['pack_id']}")
    if problems:
        raise PackError(problems)
    v = runtime_version('opt')
    head = {'pack_version': PACK_VERSION, 'pack_id': spec['name'], 'kind': 'opt', 'source': rel, 'for_sim': sim_head['pack_id'],
            'for_signature': sim_head['signature'], 'opt_kind': spec['kind'],
            'versions': {'package': v['package'], 'runtime': v['runtime_version'], 'contract': v['contract_version']},
            'sources': sources, 'built_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
    person = (sim_head.get('people') or [None])[0]
    return write_pack(out_root, head, {'opt.json': to_json(spec)}, (lambda d: opt_checks(sim_folder, d, spec, person)) if run_checks else None)


# ---------------------------------------------------------------- the lm folder of a game

def cell_id(lon, lat, year_from):
    """The id of a grid cell and its first year, such as grid_e32_n30_150 or grid_w72_s14_1300."""
    return f"grid_{'e' if lon >= 0 else 'w'}{abs(lon):g}_{'n' if lat >= 0 else 's'}{abs(lat):g}_{int(year_from)}"


def history_tools():
    if HISTORY not in sys.path:
        sys.path.insert(0, HISTORY)
    import history_eval
    import export_point
    return history_eval, export_point


def facts_checks(folder, entries, lib):
    """Every file of the facts pack loads in the engine as an LM model."""
    from src.loader_engine import LoaderEngine
    loader = LoaderEngine(lib)
    out = []
    for e in entries:
        with open(os.path.join(folder, e['file']), encoding='utf-8') as f:
            data = yaml.safe_load(f)
        ok = loader.fetch_data(data, e['id']) is not None
        out.append({'name': f"loads {e['id']}", 'result': 'pass' if ok else 'fail', 'detail': 'engine loader' if ok else str(loader.last_error)})
    return out


def build_facts(spec, out_root=STORE, lib=None, run_checks=True):
    """The facts pack: `points`, library paths of points, each written with its imports merged; `cells`, rows [lon, lat, from, to],
    each the centre of a cell of the world grid and a span of years, exported by plugins/history/export_point.py."""
    lib = lib or models_dir()
    files, entries, sources = {}, [], []
    # the anchors and calibration targets of the points, kept beside the grid of the library repository (ADR 0181)
    calib_path = os.path.join(os.path.dirname(os.path.abspath(lib)), 'models_bin', 'grid', 'calibration', 'anchors.yaml')
    calib = {}
    if spec.get('points') and os.path.isfile(calib_path):
        with open(calib_path, 'rb') as f:
            raw = f.read()
        calib = (yaml.safe_load(raw) or {}).get('points') or {}
        sources.append({'path': 'models_bin/grid/calibration/anchors.yaml', 'sha256': sha(raw)})
    for rel in spec.get('points') or []:
        flat, src = flatten(rel, lib)
        flat.pop('_sources', None)
        name = rel.rsplit('/', 1)[-1]
        if f'{name}.yaml' in files:
            raise PackError([f'facts: two points are named {name}'])
        files[f'{name}.yaml'] = yaml.safe_dump(flat, allow_unicode=True, sort_keys=False, width=1000)
        entry = {'id': name, 'file': f'{name}.yaml', 'source': rel}
        entry.update(calib.get(name) or {})
        entries.append(entry)
        sources += [x for x in src if x not in sources]
    cells = spec.get('cells') or []
    grid = None
    if cells:
        H, export_point = history_tools()
        if os.path.realpath(str(H.LIBRARY)) != os.path.realpath(lib):
            raise PackError([f'facts: cells are exported from the library of the engine, {H.LIBRARY}, not {lib}'])
        with open(H.GRID / 'grid.json', encoding='utf-8') as f:
            head = json.load(f)
        grid = {'cell_size_degrees': head['cell_size_degrees'], 'years': head['years']}
        for name in ('grid.json', head['cells_file']):
            with open(H.GRID / name, 'rb') as f:
                sources.append({'path': f'models_bin/grid/{name}', 'sha256': sha(f.read())})
        for f in sorted(H.LAYERS.glob('*/*.yaml')):
            if f.parent.name in ('zones', 'rules', 'regions', 'mechanisms'):
                with open(f, 'rb') as fh:
                    sources.append({'path': H.rel(f), 'sha256': sha(fh.read())})
        work = tempfile.mkdtemp(prefix='temp_lm_pack_facts_')
        try:
            for row in cells:
                lon, lat, y_from, y_to = row
                cid = cell_id(lon, lat, y_from)
                out = os.path.join(work, f'{cid}.yaml')
                export_point.main(float(lon), float(lat), int(y_from), int(y_to), out)
                with open(out, encoding='utf-8') as f:
                    files[f'{cid}.yaml'] = f.read()
                entries.append({'id': cid, 'file': f'{cid}.yaml', 'cell': [lon, lat, y_from, y_to]})
        finally:
            shutil.rmtree(work, ignore_errors=True)
    head = {'pack_version': PACK_VERSION, 'pack_id': FACTS, 'kind': 'facts', 'entries': entries, 'grid': grid,
            'sources': sources, 'built_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
    return write_pack(out_root, head, files, (lambda d: facts_checks(d, entries, lib)) if run_checks else None)


def listing(folder):
    out = {}
    for dirpath, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in ('__pycache__', 'node_modules'))
        for fn in sorted(files):
            if fn != STAMP:
                full = os.path.join(dirpath, fn)
                with open(full, 'rb') as f:
                    out[os.path.relpath(full, folder).replace('\\', '/')] = sha(f.read())
    return out


def vendor(package, target):
    """Copies runtime/<package> into target with a stamp of every file. A game never edits the copy; a change belongs here."""
    src = os.path.join(RUNTIME, package)
    if os.path.isdir(target):
        stamp_path = os.path.join(target, STAMP)
        if os.path.isfile(stamp_path):
            with open(stamp_path, encoding='utf-8') as f:
                old = json.load(f)
            if listing(target) != old['files']:
                raise PackError([f'{target} was edited after it was copied; change the plugin instead, or remove the folder'])
        shutil.rmtree(target)
    shutil.copytree(src, target, ignore=shutil.ignore_patterns('__pycache__', 'node_modules'))
    v = runtime_version(package)
    files = listing(target)
    stamp = {'notice': 'Copied by plugins/lm_pack/lm_pack.py of the LM Reference Engine. Do not edit these files; change the plugin and deploy again.',
             'package': v['package'], 'runtime_version': v['runtime_version'], 'contract_version': v['contract_version'],
             'digest': sha(''.join(f'{k}:{files[k]}\n' for k in sorted(files))), 'files': files}
    with open(os.path.join(target, STAMP), 'w', encoding='utf-8', newline='\n') as f:
        f.write(to_json(stamp))


def check_runtime(lm_dir):
    problems = []
    for package in ('sim', 'opt'):
        target = os.path.join(lm_dir, 'runtime', package)
        if not os.path.isdir(target):
            continue
        with open(os.path.join(target, STAMP), encoding='utf-8') as f:
            stamp = json.load(f)
        if listing(target) != stamp['files']:
            problems.append(f'runtime/{package} differs from its stamp')
        if stamp['runtime_version'] != runtime_version(package)['runtime_version']:
            problems.append(f"runtime/{package} is {stamp['runtime_version']}, the plugin has {runtime_version(package)['runtime_version']}: deploy again")
    return problems


def deploy(lm_dir, lib=None, run_checks=True, config=None, store_dir=None):
    """Makes every pack deploy.yaml asks for, installs them into lm/packs, writes lm/slots.json and copies the runtimes. Packs no slot
    names any more are removed. Nothing is installed when a pack fails its checks. When config is given, it is saved as deploy.yaml
    only after successful generation and installation, so the saved selection can be repeated later."""
    if config is None:
        with open(os.path.join(lm_dir, 'deploy.yaml'), encoding='utf-8') as f:
            order = yaml.safe_load(f) or {}
    else:
        order = config
        os.makedirs(lm_dir, exist_ok=True)
    slots = order.get('slots') or {}
    store_dir = store_dir or STORE
    work = tempfile.mkdtemp(prefix='temp_lm_pack_deploy_')
    made, failed, sims = {}, [], {}
    try:
        for slot, s in slots.items():
            if 'sim' in s:
                folder = build_sim(s['sim'], s.get('people') or [], work, lib, run_checks)
                sims[s['sim']] = folder
                made[slot] = folder
        for slot, s in slots.items():
            if 'opt' in s:
                sim_rel = s.get('for') or s['opt']
                if sim_rel not in sims:
                    raise PackError([f'slot {slot}: its opt pack is for {sim_rel}, which no sim slot of deploy.yaml makes'])
                made[slot] = build_opt(s['opt'], sims[sim_rel], work, lib, int(s.get('grid', GRID)), run_checks)
        if order.get('facts'):
            if FACTS in slots:
                raise PackError([f'a slot may not be named {FACTS}; the name is kept for the facts pack'])
            made[FACTS] = build_facts(order['facts'], work, lib, run_checks)
        for slot, folder in made.items():
            with open(os.path.join(folder, 'pack.json'), encoding='utf-8') as f:
                head = json.load(f)
            if head['status'] == 'failed':
                failed.append(f"{slot}: {head['pack_id']} failed " + ', '.join(c['name'] + ' (' + c['detail'] + ')' for c in head['checks'] if c['result'] == 'fail'))
        if failed:
            raise PackError(failed)
        packs_dir = os.path.join(lm_dir, 'packs')
        os.makedirs(packs_dir, exist_ok=True)
        ids = {}
        for slot, folder in made.items():
            pid = os.path.basename(folder)
            ids[slot] = pid
            dest = os.path.join(packs_dir, pid)
            if os.path.isdir(dest):
                shutil.rmtree(dest)
            shutil.copytree(folder, dest)
        for old in os.listdir(packs_dir):
            if old not in ids.values():
                shutil.rmtree(os.path.join(packs_dir, old))
        with open(os.path.join(lm_dir, 'slots.json'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(to_json({'slots': {k: v for k, v in ids.items() if k != FACTS}}))   # the facts pack is no slot of a runtime
        if any('sim' in s for s in slots.values()):
            vendor('sim', os.path.join(lm_dir, 'runtime', 'sim'))
        elif os.path.isdir(os.path.join(lm_dir, 'runtime', 'sim')):
            shutil.rmtree(os.path.join(lm_dir, 'runtime', 'sim'))
        if any('opt' in s for s in slots.values()):
            vendor('opt', os.path.join(lm_dir, 'runtime', 'opt'))
        elif os.path.isdir(os.path.join(lm_dir, 'runtime', 'opt')):
            shutil.rmtree(os.path.join(lm_dir, 'runtime', 'opt'))
        os.makedirs(store_dir, exist_ok=True)
        for folder in made.values():
            dest = os.path.join(store_dir, os.path.basename(folder))
            if os.path.isdir(dest):
                shutil.rmtree(dest)
            shutil.copytree(folder, dest)
        if config is not None:
            with open(os.path.join(lm_dir, 'deploy.yaml'), 'w', encoding='utf-8', newline='\n') as f:
                f.write(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
        return ids
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('deploy')
    d.add_argument('lm_dir')
    d.add_argument('--no-checks', action='store_true')
    b = sub.add_parser('build')
    b.add_argument('path')
    b.add_argument('--people', nargs='*', default=[])
    b.add_argument('--opt', action='store_true')
    b.add_argument('--out', default=STORE)
    c = sub.add_parser('check')
    c.add_argument('lm_dir')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'deploy':
            ids = deploy(a.lm_dir, run_checks=not a.no_checks)
            print('installed: ' + ', '.join(f'{s}={p}' for s, p in ids.items()))
        elif a.cmd == 'build':
            folder = build_sim(a.path, a.people, a.out)
            print(folder)
            if a.opt:
                print(build_opt(a.path, folder, a.out))
        else:
            problems = check_runtime(a.lm_dir)
            print('\n'.join(problems) or 'runtime copies match their stamps and the plugin')
            return 1 if problems else 0
    except PackError as e:
        print('\n'.join(e.problems), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
