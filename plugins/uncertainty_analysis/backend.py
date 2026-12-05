import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from uq_core import (ProblemError, default_x, describe_problem, evaluate_ensemble,  # noqa: E402
                     load_problem, make_design, stats)

DEFAULT_SAMPLES = 200
MAX_SAMPLES = 5000


def _common(inputs):
    """Model path, optimizer override, sample count, seed and design method from a request."""
    params = inputs.get('params', inputs)
    path = params.get('model')
    if not path:
        raise ValueError("params.model, the model path relative to models/, is required")
    n = int(params.get('n_samples', DEFAULT_SAMPLES))
    if not 1 <= n <= MAX_SAMPLES:
        raise ValueError(f"n_samples must lie between 1 and {MAX_SAMPLES}")
    return (path, params.get('override'), n, int(params.get('seed', 0)), params.get('design', 'mc'), params)


def _answer(fn, inputs):
    """Runs fn(inputs); a problem the user can fix comes back as success false with its message."""
    try:
        out = fn(inputs)
    except (ValueError, ProblemError) as e:
        return {'success': False, 'error': str(e)}
    out['success'] = True
    return out


class UncertaintyAnalysis:
    """Uncertainty of one regimen of a model under its parameter distributions."""

    def __init__(self, context):
        self.ctx = context

    def run(self, inputs):
        try:
            return {'result_type': 'json', 'title': 'Uncertainty', 'data': self._evaluate(inputs)}
        except (ValueError, ProblemError) as e:
            return {'result_type': 'text', 'error': str(e)}

    def endpoint_parameters(self, inputs):
        """The uncertain parameters of a model and their distributions."""
        return _answer(self._parameters, inputs)

    def endpoint_info(self, inputs):
        """Everything a page needs to set up a run: decision dimensions with their bounds or choices,
        objectives, constraints, uncertain parameters, the startpoint and the saved Pareto front."""
        return _answer(self._info, inputs)

    def endpoint_evaluate(self, inputs):
        """Distribution of every objective and constraint for one decision vector.

        params: model, x (default: the startpoint as written), n_samples, seed,
        design ('mc' or 'lhs'), override (merged into the optimization block).
        """
        return _answer(self._evaluate, inputs)

    def _parameters(self, inputs):
        path, override, _, _, _, _ = _common(inputs)
        problem = load_problem(self.ctx.fetch_model, path, override)
        return {'model': path,
                'parameters': [{'name': n, 'distribution': d} for n, d in sorted(problem.param_distributions.items())]}

    def _info(self, inputs):
        path, override, _, _, _, _ = _common(inputs)
        problem = load_problem(self.ctx.fetch_model, path, override)
        out = describe_problem(problem)
        out['model'] = path
        return out

    def _evaluate(self, inputs):
        path, override, n, seed, method, params = _common(inputs)
        problem = load_problem(self.ctx.fetch_model, path, override)
        x = params.get('x') or default_x(problem)
        if len(x) != problem.n_var:
            raise ValueError(f"x has {len(x)} values, the problem has {problem.n_var} decision dimensions")
        design = make_design(problem.param_distributions, n, seed, method)
        F, G = evaluate_ensemble(problem, x, design)
        F_display = F * [(-1.0 if o.get('direction', 'minimize') == 'maximize' else 1.0) for o in problem.objectives]
        probs = stats.satisfaction_probability(G)
        return {
            'model': path,
            'x': problem.snap_x(x),
            'decision_var_labels': problem.decision_var_labels,
            'design': design.to_dict(),
            'parameter_values': {name: design.values[:, j].tolist() for j, name in enumerate(design.names)},
            'objectives': [{'variable': o['variable'], 'metric': o.get('metric', 'final'),
                            'direction': o.get('direction', 'minimize'), 'summary': stats.summary(F_display[:, j]),
                            'values': F_display[:, j].tolist()}
                           for j, o in enumerate(problem.objectives)],
            'constraints': [{'variable': c['variable'], 'condition': c.get('condition', ''),
                             'satisfaction_probability': probs[j], 'violation_summary': stats.summary(G[:, j]),
                             'values': G[:, j].tolist()}
                            for j, c in enumerate(problem.constraints)],
            'solver': problem.solver.info(),
        }
