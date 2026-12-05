import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), 'uncertainty_analysis'))

from uq_core import ProblemError, load_problem, make_design  # noqa: E402
from robust_core import DEFAULT_LEVELS, front_robustness, robust_optimize  # noqa: E402

OPTIMIZE_SAMPLES = 30
FRONT_SAMPLES = 200
MAX_SAMPLES = 5000


def _setup(inputs, default_samples):
    params = inputs.get('params', inputs)
    path = params.get('model')
    if not path:
        raise ValueError("params.model, the model path relative to models/, is required")
    n = int(params.get('n_samples', default_samples))
    if not 1 <= n <= MAX_SAMPLES:
        raise ValueError(f"n_samples must lie between 1 and {MAX_SAMPLES}")
    return path, params.get('override'), n, int(params.get('seed', 0)), params.get('design', 'mc'), params


def _answer(fn, inputs):
    """Runs fn(inputs); a problem the user can fix comes back as success false with its message."""
    try:
        out = fn(inputs)
    except (ValueError, ProblemError) as e:
        return {'success': False, 'error': str(e)}
    out.setdefault('success', True)
    return out


class RobustOptimization:
    """Optimization under parameter uncertainty and the robustness of a Pareto front."""

    def __init__(self, context):
        self.ctx = context

    def run(self, inputs):
        params = inputs.get('params', inputs)
        action = params.get('action', 'front_robustness')
        handler = {'optimize': self._optimize, 'front_robustness': self._front_robustness}.get(action)
        if handler is None:
            return {'result_type': 'text', 'error': f"Unknown action {action!r}"}
        try:
            return {'result_type': 'json', 'title': 'Robust optimization', 'data': handler(inputs)}
        except (ValueError, ProblemError) as e:
            return {'result_type': 'text', 'error': str(e)}

    def endpoint_optimize(self, inputs):
        """params: model, override, n_samples, seed, design, aggregate (one spec or one per objective),
        chance_alpha (one level or one per constraint; omitted = constraints by their mean)."""
        return _answer(self._optimize, inputs)

    def endpoint_front_robustness(self, inputs):
        """params: model, override, front (list of decision vectors; default: the model's saved
        optimization.results.pareto_front), n_samples, seed, design, levels."""
        return _answer(self._front_robustness, inputs)

    def _optimize(self, inputs):
        path, override, n, seed, method, params = _setup(inputs, OPTIMIZE_SAMPLES)
        problem = load_problem(self.ctx.fetch_model, path, override)
        design = make_design(problem.param_distributions, n, seed, method)
        result = robust_optimize(problem, design, params.get('aggregate', 'mean'), params.get('chance_alpha'))
        result['model'] = path
        return result

    def _front_robustness(self, inputs):
        path, override, n, seed, method, params = _setup(inputs, FRONT_SAMPLES)
        problem = load_problem(self.ctx.fetch_model, path, override)
        xs = params.get('front') or problem.warm_x
        if not xs:
            raise ValueError("No front given and the model has no saved optimization.results.pareto_front")
        design = make_design(problem.param_distributions, n, seed, method)
        result = front_robustness(problem, xs, design, params.get('levels', DEFAULT_LEVELS))
        result['model'] = path
        return result
