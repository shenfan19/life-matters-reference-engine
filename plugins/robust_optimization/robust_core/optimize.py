"""Multi-objective optimization under parameter uncertainty.

Every candidate is evaluated on the same sample design (common random numbers).
Each objective is reduced over the samples by its own aggregate (mean, median,
worst:q or cvar:q, see uq_core.stats). Constraints are either reduced by their
mean, as the engine's own optimizer does, or turned into chance constraints:
constraint j must hold in at least the share 1 - alpha_j of the samples. A None level keeps
that constraint on its mean.
"""

from typing import Callable, Dict, List, Optional, Sequence, Union

import numpy as np

from src.optimizer_backends import _run_nsga2

from uq_core import evaluate_ensemble, stats


def _per_objective(aggregate: Union[str, Sequence[str]], n_obj: int) -> List[str]:
    specs = [aggregate] * n_obj if isinstance(aggregate, str) else list(aggregate)
    if len(specs) != n_obj:
        raise ValueError(f"{len(specs)} aggregates given for {n_obj} objectives")
    for s in specs:
        stats.parse_aggregate(s)
    return specs


def _per_constraint(chance_alpha, n_con: int) -> Optional[List[Optional[float]]]:
    """One chance level per constraint, None for a constraint held by its mean; None if no chance constraint."""
    if chance_alpha is None:
        return None
    alphas = [chance_alpha] * n_con if isinstance(chance_alpha, (int, float)) else list(chance_alpha)
    if len(alphas) != n_con:
        raise ValueError(f"{len(alphas)} chance levels given for {n_con} constraints")
    alphas = [None if a is None else float(a) for a in alphas]
    if any(a is not None and not 0 <= a < 1 for a in alphas):
        raise ValueError("chance levels alpha must lie in [0, 1)")
    return None if all(a is None for a in alphas) else alphas


def robust_objective(problem, design, aggregate: Union[str, Sequence[str]] = 'mean', chance_alpha=None) -> Callable:
    """The evaluate(x) -> (f, g) the search backends take, built on the design."""
    specs = _per_objective(aggregate, problem.n_obj)
    alphas = _per_constraint(chance_alpha, problem.n_con)

    def evaluate(x):
        F, G = evaluate_ensemble(problem, x, design)
        f = stats.aggregate_columns(F, specs)
        if not problem.n_con:
            return f, []
        means = np.mean(G, axis=0).tolist()
        if alphas is None:
            return f, means
        probs = stats.satisfaction_probability(G)
        return f, [m if a is None else (1.0 - a) - p for a, p, m in zip(alphas, probs, means)]

    return evaluate


def robust_optimize(problem, design, aggregate: Union[str, Sequence[str]] = 'mean', chance_alpha=None,
                    progress_callback: Optional[Callable[[Dict], bool]] = None) -> Dict:
    """NSGA-II on the robust objective. Returns the engine's result shape plus the robust settings."""
    evaluate = robust_objective(problem, design, aggregate, chance_alpha)
    result = _run_nsga2(evaluate, problem.n_var, problem.n_obj, problem.n_con,
                        problem.bounds_lo, problem.bounds_hi, problem.pop_size, problem.n_gen, problem.seed,
                        problem.objectives, progress_callback=progress_callback or (lambda entry: False),
                        warm_x=problem.warm_x)
    if result.get('success'):
        for p in result.get('pareto_front', []):
            if 'x' in p:
                p['x'] = problem.snap_x(p['x'])
        if result.get('best_x'):
            result['best_x'] = problem.snap_x(result['best_x'])
    result['objectives'] = problem.objectives
    result['decision_var_labels'] = problem.decision_var_labels
    result['robust'] = {
        'aggregate': _per_objective(aggregate, problem.n_obj),
        'chance_alpha': _per_constraint(chance_alpha, problem.n_con),
        'design': design.to_dict(),
    }
    result['solver'] = problem.solver.info()
    return result
