"""Engine endpoints of the lm_pack plugin: the same functions as the command line of lm_pack.py, for the GUI and for tools.

    deploy   {lm_dir}                       make and install the packs lm/deploy.yaml asks for
    build    {path, people, opt}             make a sim pack (and its opt pack) into output/packs
    check    {lm_dir}                        verify the runtime copies of a game
"""
import os
import sys
from pathlib import Path
import base64
import importlib
import shutil
import tempfile
import zipfile
import io
import inspect
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lm_pack as lp  # noqa: E402
# The plugin manager reloads backend.py per call; reload its helper too so fixes to
# build/deploy are effective in the already-running development engine process.
lp = importlib.reload(lp)

try:
    from paths import SCS_MODE  # the engine's settings, when the plugin runs inside it
except Exception:
    SCS_MODE = False


class LmPack:
    def __init__(self, context):
        self.ctx = context

    def _lib(self):
        try:
            return self.ctx.models_directory
        except Exception:
            return None

    @staticmethod
    def _deploy_isolated(lm_dir, lib, config, store_dir):
        """Deploy into a temporary tree, including when the engine cached an older plugin API."""
        deploy = lp.deploy
        parameters = inspect.signature(deploy).parameters
        kwargs = {}
        if 'config' in parameters:
            kwargs['config'] = config
        if 'store_dir' in parameters:
            kwargs['store_dir'] = store_dir
            return deploy(lm_dir, lib, True, **kwargs)
        # Older cached lm_pack modules write to the module-level STORE. Redirect it
        # for this call so downloads remain isolated and do not overwrite user packs.
        old_store = getattr(lp, 'STORE', None)
        if old_store is not None:
            lp.STORE = store_dir
        try:
            return deploy(lm_dir, lib, True, **kwargs)
        finally:
            if old_store is not None:
                lp.STORE = old_store

    @staticmethod
    def _refuse_in_scs():
        return {'success': False, 'error': 'this deployment does not write files'} if SCS_MODE else None

    def endpoint_deploy(self, inputs):
        refused = self._refuse_in_scs()
        if refused:
            return refused
        try:
            ids = lp.deploy(str(inputs.get('lm_dir', '')), self._lib(), not inputs.get('no_checks'))
        except (lp.PackError, OSError) as e:
            return {'success': False, 'error': 'deploy failed', 'problems': getattr(e, 'problems', [str(e)])}
        return {'success': True, 'slots': ids}

    def endpoint_build(self, inputs):
        refused = self._refuse_in_scs()
        if refused:
            return refused
        try:
            sim = lp.build_sim(str(inputs.get('path', '')), inputs.get('people') or [], lp.STORE, self._lib())
            out = {'success': True, 'sim': os.path.basename(sim)}
            if inputs.get('opt'):
                out['opt'] = os.path.basename(lp.build_opt(str(inputs.get('path', '')), sim, lp.STORE, self._lib()))
            return out
        except lp.PackError as e:
            return {'success': False, 'error': 'build failed', 'problems': e.problems}

    def endpoint_check(self, inputs):
        problems = lp.check_runtime(str(inputs.get('lm_dir', '')))
        return {'success': not problems, 'problems': problems}

    def endpoint_catalog(self, inputs):
        """List game models that can be used as sim systems, people or opt sources in the pack UI."""
        root = Path(self._lib()) / 'games'
        items = []
        if not root.is_dir():
            return {'success': True, 'models': []}
        for path in sorted(root.rglob('*.yaml')):
            try:
                data = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
            except (OSError, yaml.YAMLError):
                continue
            rel = path.relative_to(Path(self._lib())).as_posix()[:-5]
            meta = data.get('metadata') or {}
            sim = data.get('simulation') or {}
            opt = data.get('optimization') or {}
            # Only files directly inside games/<game>/ are selectable systems.
            # Components and other implementation details belong in subfolders.
            game_root_model = len(rel.split('/')) == 3
            channels = []
            for name in sim.get('output_variables') or []:
                var = (data.get('variables') or {}).get(name) or {}
                channels.append({'name': name, 'unit': var.get('unit', ''), 'description': var.get('description', '')})
            opt_channels = [x.get('variable') for x in (opt.get('objectives') or []) + (opt.get('constraints') or []) if x.get('variable')]
            items.append({'path': rel, 'name': meta.get('name') or path.stem,
                          'description': (meta.get('description') or {}).get('problem', '') if isinstance(meta.get('description'), dict) else str(meta.get('description') or ''),
                          'sim': bool(sim.get('output_variables')) and game_root_model,
                          'opt': bool(opt) and game_root_model,
                          'channels': channels, 'opt_channels': opt_channels})
        return {'success': True, 'models': items}

    def endpoint_model_overview(self, inputs):
        """Summarize a flattened model's complete LM interface and compatible role variants."""
        rel = str(inputs.get('sim', '')).strip().removesuffix('.yaml')
        if not rel:
            return {'success': False, 'error': 'choose an LM model file'}
        try:
            flat, sources = lp.flatten(rel, self._lib())
            problems = []
            inputs_summary = lp.inputs_of(flat, problems)
            outputs_summary = lp.outputs_of(flat, problems)
            sim = flat.get('simulation') or {}
            step_cfg = sim.get('step_size') or {}
            step_value, step_unit = step_cfg.get('value', 1), str(step_cfg.get('unit', 'minute')).lower().rstrip('s')
            runtime_problems = []
            try:
                step_value_minutes = lp.step_minutes(sim)
            except lp.PackError as e:
                step_value_minutes = None
                runtime_problems = e.problems
            roles = []
            root = Path(self._lib()) / 'games'
            for path in sorted(root.rglob('*.yaml')):
                candidate = path.relative_to(Path(self._lib())).as_posix()[:-5]
                if '/people/' not in f'/{candidate}/':
                    continue
                try:
                    person_flat, _ = lp.flatten(candidate, self._lib())
                    issues = []
                    name, _, _ = lp.person_of(flat, candidate, self._lib(), issues)
                    if not issues:
                        roles.append({'path': candidate, 'name': name,
                                      'description': ((person_flat.get('metadata') or {}).get('description') or '')})
                except (lp.PackError, OSError, yaml.YAMLError):
                    continue
            return {'success': True, 'path': rel, 'name': (flat.get('metadata') or {}).get('name') or rel.rsplit('/', 1)[-1],
                    'step_value': step_value, 'step_unit': step_unit, 'step_minutes': step_value_minutes,
                    'runtime_supported': not runtime_problems, 'runtime_problems': runtime_problems,
                    'counts': {'imports': max(0, len(sources) - 1),
                    'inputs': len(inputs_summary), 'outputs': len(outputs_summary),
                    'states': sum(1 for v in (flat.get('variables') or {}).values() if (v or {}).get('type') == 'state'),
                    'parameters': sum(1 for v in (flat.get('variables') or {}).values() if (v or {}).get('type') == 'parameter'),
                    'equations': len(flat.get('equations') or {}), 'plans': len(sim.get('plans') or [])},
                    'inputs': inputs_summary, 'outputs': outputs_summary,
                    'parts': [{'path': s['path'], 'sha256': s['sha256']} for s in sources], 'people': roles,
                    'optimization': bool(flat.get('optimization')),
                    'problems': problems}
        except (lp.PackError, OSError, yaml.YAMLError, ValueError) as e:
            return {'success': False, 'error': 'could not summarize model', 'problems': getattr(e, 'problems', [str(e)])}

    def endpoint_download_model_pack(self, inputs):
        """Download the model data pack (flat LM system plus only the explicitly selected role variants)."""
        sim_source = str(inputs.get('sim', '')).strip().removesuffix('.yaml')
        people = inputs.get('people') or []
        if not sim_source or not isinstance(people, list) or any(not isinstance(p, str) for p in people):
            return {'success': False, 'error': 'choose a model file and valid people models'}
        try:
            config = {'slots': {'body': {'sim': sim_source, 'people': [p.removesuffix('.yaml') for p in people]}}}
            tmp = tempfile.mkdtemp(prefix='temp_lm_model_pack_')
            try:
                lm_dir = os.path.join(tmp, 'lm')
                slots = self._deploy_isolated(lm_dir, self._lib(), config, os.path.join(tmp, 'store'))
                pack_id = slots['body']
                archive_data = io.BytesIO()
                with zipfile.ZipFile(archive_data, 'w', zipfile.ZIP_DEFLATED) as archive:
                    for base, dirs, files in os.walk(os.path.join(lm_dir, 'packs', pack_id)):
                        dirs.sort()
                        for name in sorted(files):
                            full = os.path.join(base, name)
                            rel = os.path.relpath(full, tmp).replace('\\', '/')
                            archive.write(full, rel)
                    for rel in ('lm/slots.json', 'lm/deploy.yaml'):
                        archive.write(os.path.join(lm_dir, rel.removeprefix('lm/')), rel)
                    archive.writestr('README.txt', 'Model data pack. Merge the lm/ folder into the game. It contains the flattened model, its complete declared I/O contract, and the selected People variants. Install the Sim runtime pack separately to run it.\n')
                overview = self.endpoint_model_overview({'sim': sim_source})
                return {'success': True, 'filename': 'lm-model-pack.zip', 'zip_base64': base64.b64encode(archive_data.getvalue()).decode('ascii'),
                        'pack_id': pack_id, 'slots': slots, 'people': [p.removesuffix('.yaml') for p in people],
                        'overview': overview if overview.get('success') else None}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        except (lp.PackError, OSError, yaml.YAMLError, ValueError) as e:
            return {'success': False, 'error': 'model pack build failed', 'problems': getattr(e, 'problems', [str(e)])}

    def _download_runtime_pack(self, inputs, kind):
        """Build sim or opt in an isolated tree; return only that runtime pack plus shared slot metadata."""
        sim_source = str(inputs.get('sim', '')).strip().removesuffix('.yaml')
        opt_source = sim_source if kind == 'opt' else ''
        people = inputs.get('people') or []
        if not sim_source:
            return {'success': False, 'error': 'choose an LM model file'}
        if not isinstance(people, list) or any(not isinstance(p, str) for p in people):
            return {'success': False, 'error': 'people must be a list of model paths'}
        try:
            sim_flat, _ = lp.flatten(sim_source, self._lib())
            declared = list((sim_flat.get('simulation') or {}).get('output_variables') or [])
            channels = declared
            config = {'slots': {'body': {'sim': sim_source, 'people': [p.removesuffix('.yaml') for p in people]}}}
            if opt_source:
                config['slots']['diet'] = {'opt': opt_source, 'for': sim_source}
            tmp = tempfile.mkdtemp(prefix='temp_lm_pack_download_')
            try:
                lm_dir = os.path.join(tmp, 'lm')
                store = os.path.join(tmp, 'store')
                slots = self._deploy_isolated(lm_dir, self._lib(), config, store)
                chosen_slot = 'diet' if kind == 'opt' else 'body'
                chosen_id = slots[chosen_slot]
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
                    for base, dirs, files in os.walk(lm_dir):
                        dirs.sort()
                        for name in sorted(files):
                            full = os.path.join(base, name)
                            rel = os.path.relpath(full, tmp).replace('\\', '/')
                            keep = kind == 'opt' and rel in ('lm/slots.json', 'lm/deploy.yaml')
                            keep = keep or (kind == 'opt' and rel.startswith(f'lm/packs/{chosen_id}/'))
                            keep = keep or rel.startswith(f"lm/runtime/{'opt' if kind == 'opt' else 'sim'}/")
                            if keep:
                                archive.write(full, rel)
                    if kind == 'opt':
                        archive.writestr('README.txt', 'Opt pack download. Merge the lm/ folder after installing the Model data pack and Sim runtime for the same LM file and people selection. This archive includes the combined slots.json and deploy.yaml metadata. Keep adapter.yaml in place.\n')
                    else:
                        archive.writestr('README.txt', 'Sim runtime driver. Merge this lm/runtime/sim folder after installing the matching Model Pack. Keep adapter.yaml and model pack data in place.\n')
                return {'success': True, 'filename': f'lm-{kind}-pack.zip', 'zip_base64': base64.b64encode(buffer.getvalue()).decode('ascii'),
                        'slots': slots, 'pack_id': chosen_id, 'channels': channels,
                        'requires_sim': slots.get('body') if kind == 'opt' else None}
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        except (lp.PackError, OSError, yaml.YAMLError, ValueError) as e:
            return {'success': False, 'error': 'model pack build failed', 'problems': getattr(e, 'problems', [str(e)])}

    def endpoint_download_sim(self, inputs):
        """Download the model-independent Sim runtime only."""
        buffer = io.BytesIO()
        try:
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
                runtime = Path(HERE) / 'runtime' / 'sim'
                for path in sorted(runtime.rglob('*')):
                    if path.is_file() and '__pycache__' not in path.parts:
                        archive.write(str(path), (Path('lm') / 'runtime' / 'sim' / path.relative_to(runtime)).as_posix())
                archive.writestr('README.txt', 'Generic Sim runtime. It is independent of model files. Merge lm/runtime/sim into the game after installing its Model data pack.\n')
            return {'success': True, 'filename': 'lm-sim-runtime.zip', 'zip_base64': base64.b64encode(buffer.getvalue()).decode('ascii'),
                    'runtime': lp.runtime_version('sim')}
        except OSError as e:
            return {'success': False, 'error': 'could not package the Sim runtime', 'problems': [str(e)]}

    def endpoint_download_opt(self, inputs):
        return self._download_runtime_pack(inputs, 'opt')

    def run(self, inputs):
        return self.endpoint_check(inputs)
