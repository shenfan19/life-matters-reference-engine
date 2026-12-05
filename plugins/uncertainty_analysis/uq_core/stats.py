"""Statistics over ensemble results. Pure functions on arrays, no engine imports.

Objective values are in the minimized form the search uses: a larger value is
worse for every objective, whatever its direction in the model.
Constraint values follow the engine convention: G > 0 is a violation.
"""

from typing import Dict, List, Sequence

import numpy as np

SUMMARY_QUANTILES = (0.05, 0.1, 0.5, 0.9, 0.95)


def parse_aggregate(spec: str):
    """'mean', 'median', 'worst:q' or 'cvar:q', with 0 < q <= 1 the share of worst outcomes considered."""
    spec = str(spec).strip().lower()
    if spec in ('mean', 'median'):
        return spec, None
    if ':' in spec:
        kind, q = spec.split(':', 1)
        q = float(q)
        if kind in ('worst', 'cvar') and 0 < q <= 1:
            return kind, q
    raise ValueError(f"Unknown aggregate {spec!r}: use mean, median, worst:q or cvar:q with 0 < q <= 1")


def aggregate(values: Sequence[float], spec: str) -> float:
    """One number for a sample of minimized objective values.

    worst:q is the value exceeded only by the worst share q of outcomes, a
    pessimistic quantile. cvar:q is the mean of that worst share, the conditional
    value at risk.
    """
    v = np.asarray(values, dtype=float)
    kind, q = parse_aggregate(spec)
    if kind == 'mean':
        return float(np.mean(v))
    if kind == 'median':
        return float(np.median(v))
    if kind == 'worst':
        return float(np.quantile(v, 1.0 - q))
    k = max(1, int(np.ceil(q * len(v))))
    return float(np.mean(np.sort(v)[-k:]))


def aggregate_columns(F: np.ndarray, specs: List[str]) -> List[float]:
    """Aggregate each objective column of F (n_samples, n_obj) with its own spec."""
    F = np.atleast_2d(F)
    return [aggregate(F[:, j], specs[j]) for j in range(F.shape[1])]


def satisfaction_probability(G: np.ndarray) -> List[float]:
    """Share of samples in which each constraint holds, per column of G (n_samples, n_con)."""
    G = np.atleast_2d(G)
    if G.shape[1] == 0:
        return []
    return [float(np.mean(G[:, j] <= 0)) for j in range(G.shape[1])]


def summary(values: Sequence[float]) -> Dict[str, float]:
    v = np.asarray(values, dtype=float)
    out = {'mean': float(np.mean(v)), 'std': float(np.std(v, ddof=1)) if len(v) > 1 else 0.0,
           'min': float(np.min(v)), 'max': float(np.max(v))}
    for q in SUMMARY_QUANTILES:
        out[f'q{int(round(q * 100)):02d}'] = float(np.quantile(v, q))
    return out


def nondominated_mask(F: np.ndarray) -> np.ndarray:
    """True for the rows of F (n_points, n_obj) that no other row dominates, all objectives minimized."""
    F = np.atleast_2d(np.asarray(F, dtype=float))
    n = F.shape[0]
    mask = np.ones(n, dtype=bool)
    for i in range(n):
        others = np.delete(F, i, axis=0)
        if len(others) and np.any(np.all(others <= F[i], axis=1) & np.any(others < F[i], axis=1)):
            mask[i] = False
    return mask


def pareto_probability(F3: np.ndarray, feasible: np.ndarray = None) -> List[float]:
    """The share of samples in which each point is Pareto-optimal among the points.

    F3 is (n_samples, n_points, n_obj). With `feasible` (n_samples, n_points) a point
    counts in a sample only if it is feasible there and no feasible point dominates it.
    """
    F3 = np.asarray(F3, dtype=float)
    n_samples, n_points = F3.shape[0], F3.shape[1]
    feas = np.ones((n_samples, n_points), dtype=bool) if feasible is None else np.asarray(feasible, dtype=bool)
    hits = np.zeros(n_points)
    for s in range(n_samples):
        idx = np.flatnonzero(feas[s])
        if len(idx):
            hits[idx] += nondominated_mask(F3[s, idx])
    return (hits / n_samples).tolist()


def attainment_surface_2d(F3: np.ndarray, level: float) -> List[List[float]]:
    """The empirical attainment surface of two minimized objectives at a level in (0, 1].

    Each sample s gives the set of outcomes F3[s] of the evaluated points. A point z
    of the objective plane is attained in sample s when some outcome of that sample is
    no worse than z in both objectives. The level surface is the boundary of the region
    attained in at least the share `level` of samples; level 0.5 is the median front,
    0.1 an optimistic and 0.9 a pessimistic front. Returned as staircase corners sorted
    by the first objective.
    """
    F3 = np.asarray(F3, dtype=float)
    n_samples = F3.shape[0]
    k = max(1, int(np.ceil(level * n_samples)))
    xs = np.unique(F3[:, :, 0])
    corners = []
    last_y = None
    for x in xs:
        per_sample = []
        for s in range(n_samples):
            ok = F3[s, :, 0] <= x
            per_sample.append(np.min(F3[s, ok, 1]) if np.any(ok) else np.inf)
        y = float(np.sort(per_sample)[k - 1])
        if np.isfinite(y) and (last_y is None or y < last_y):
            corners.append([float(x), y])
            last_y = y
    return corners
