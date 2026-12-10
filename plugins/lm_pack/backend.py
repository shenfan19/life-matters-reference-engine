"""Engine endpoints of the lm_pack plugin: the same functions as the command line of lm_pack.py, for the GUI and for tools.

    deploy   {lm_dir}                       make and install the packs lm/deploy.yaml asks for
    build    {path, people, opt}             make a sim pack (and its opt pack) into output/packs
    check    {lm_dir}                        verify the runtime copies of a game
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lm_pack as lp  # noqa: E402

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

    def run(self, inputs):
        return self.endpoint_check(inputs)
