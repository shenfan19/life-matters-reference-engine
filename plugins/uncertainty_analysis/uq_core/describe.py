"""A plain description of an optimization problem, for pages and other callers outside Python."""

from datetime import date, timedelta
from typing import Dict, List

from .ensemble import default_x


def _options(spec: Dict) -> List[str]:
    kind = spec['kind']
    if kind in ('time_start', 'time_end'):
        return [str(s) for s in spec['slots']]
    if kind == 'days':
        return [','.join(str(d) for d in p) for p in spec['patterns']]
    if kind in ('date_start', 'date_end'):
        start = date.fromisoformat(spec['window_start'])
        return [(start + timedelta(days=i)).isoformat() for i in range(int(spec['n_days']) + 1)]
    return []


def describe_problem(problem) -> Dict:
    """Decision dimensions, objectives, constraints, uncertain parameters, the startpoint and the saved front.

    A dimension of kind `value` is continuous between `lo` and `hi`, snapped to `step` when one is given.
    Every other kind is an index into `options`, which names each choice.
    """
    dims = []
    for spec, label, lo, hi in zip(problem.var_specs, problem.decision_var_labels, problem.bounds_lo, problem.bounds_hi):
        d = {'label': label, 'kind': spec['kind'], 'variable': spec['variable'], 'lo': float(lo), 'hi': float(hi)}
        if spec['kind'] == 'value':
            if spec.get('step'):
                d['step'] = float(spec['step'])
        else:
            d['options'] = _options(spec)
        dims.append(d)

    results = problem.opt_block.get('results') or {}
    saved = results.get('pareto_front', []) if isinstance(results, dict) else []
    saved_front = [{'x': [float(v) for v in p['x']], 'f': [float(v) for v in p.get('f', [])]}
                   for p in saved if isinstance(p, dict) and isinstance(p.get('x'), list) and len(p['x']) == problem.n_var]

    return {
        'dims': dims,
        'objectives': [{'variable': o['variable'], 'metric': o.get('metric', 'final'),
                        'direction': o.get('direction', 'minimize')} for o in problem.objectives],
        'constraints': [{'variable': c['variable'], 'metric': c.get('metric', 'final'),
                         'condition': c.get('condition', '')} for c in problem.constraints],
        'parameters': [{'name': n, 'distribution': d} for n, d in sorted(problem.param_distributions.items())],
        'default_x': default_x(problem),
        'saved_front': saved_front,
        'algorithm': {'population_size': problem.pop_size, 'n_generations': problem.n_gen, 'seed': problem.seed},
    }
