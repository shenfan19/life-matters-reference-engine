"""How robust a set of candidates is, re-evaluated on one large sample design.

Typically the candidates are a Pareto front found by an optimization. All of them
are run on the same design, so in every sample they are compared on the same
parameter values. Reported per candidate: the probability that it is Pareto-optimal
among the candidates, the quantiles of every objective and the probability that
every constraint holds. With two objectives, the empirical attainment surfaces at
the requested levels as well.
"""

from typing import Dict, List, Sequence

import numpy as np

from uq_core import evaluate_ensemble, stats

DEFAULT_LEVELS = (0.1, 0.5, 0.9)


def front_robustness(problem, xs: Sequence[Sequence[float]], design, levels: Sequence[float] = DEFAULT_LEVELS) -> Dict:
    if not xs:
        raise ValueError("No candidates to evaluate")
    for x in xs:
        if len(x) != problem.n_var:
            raise ValueError(f"A candidate has {len(x)} values, the problem has {problem.n_var} decision dimensions")
    runs = [evaluate_ensemble(problem, x, design) for x in xs]
    F3 = np.stack([F for F, _ in runs], axis=1)
    G3 = np.stack([G for _, G in runs], axis=1)
    feasible = np.all(G3 <= 0, axis=2) if problem.n_con else None
    p_opt = stats.pareto_probability(F3, feasible)
    sign = np.array([(-1.0 if o.get('direction', 'minimize') == 'maximize' else 1.0) for o in problem.objectives])

    candidates: List[Dict] = []
    for i, x in enumerate(xs):
        F_disp = F3[:, i, :] * sign
        entry = {
            'x': problem.snap_x(x),
            'pareto_probability': p_opt[i],
            'objectives': [stats.summary(F_disp[:, j]) for j in range(problem.n_obj)],
        }
        if problem.n_con:
            entry['constraint_probability'] = stats.satisfaction_probability(G3[:, i, :])
            entry['feasible_probability'] = float(np.mean(feasible[:, i]))
        candidates.append(entry)

    out = {
        'objectives': problem.objectives,
        'constraints': problem.constraints,
        'decision_var_labels': problem.decision_var_labels,
        'design': design.to_dict(),
        'candidates': candidates,
        'solver': problem.solver.info(),
    }
    if problem.n_obj == 2:
        out['attainment'] = [
            {'level': float(lv),
             'points': [[float(a * sign[0]), float(b * sign[1])] for a, b in stats.attainment_surface_2d(F3, lv)]}
            for lv in levels]
    return out
