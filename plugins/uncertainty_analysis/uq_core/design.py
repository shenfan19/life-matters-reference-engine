"""Sample designs: which parameter values each run of an ensemble uses.

A design is drawn once and reused for every candidate that is evaluated on it,
so that two candidates are compared on the same draws (common random numbers).
"""

from dataclasses import dataclass
from typing import Dict, List

import numpy as np

from src.mc_utils import parse_distribution

METHODS = ('mc', 'lhs')


@dataclass
class SampleDesign:
    """n_samples rows of values for the uncertain parameters, one column per parameter."""
    names: List[str]
    distributions: List[str]
    values: np.ndarray
    seed: int
    method: str

    @property
    def n_samples(self) -> int:
        return int(self.values.shape[0])

    def row(self, i: int) -> Dict[str, float]:
        return {name: float(self.values[i, j]) for j, name in enumerate(self.names)}

    def to_dict(self) -> Dict:
        return {'parameters': [{'name': n, 'distribution': d} for n, d in zip(self.names, self.distributions)],
                'n_samples': self.n_samples, 'seed': self.seed, 'method': self.method}


def _inverse_cdf(dist: str, u: np.ndarray) -> np.ndarray:
    from scipy.stats import norm
    kind, (p1, p2) = parse_distribution(dist)
    if kind == 'normal':
        return p1 + p2 * norm.ppf(u)
    if kind == 'uniform':
        return p1 + (p2 - p1) * u
    if kind == 'lognormal':
        return np.exp(p1 + p2 * norm.ppf(u))
    raise ValueError(f"Unsupported distribution: {dist}")


def make_design(param_distributions: Dict[str, str], n_samples: int, seed: int, method: str = 'mc') -> SampleDesign:
    """Draw a design for the given {parameter: distribution string}.

    mc draws each value independently. lhs is Latin hypercube sampling: each
    parameter's range of probability is cut into n_samples equal strata and every
    stratum is used once, which covers the distribution more evenly for the same n.
    With no uncertain parameter the design has a single row and no columns.
    """
    if method not in METHODS:
        raise ValueError(f"design method must be one of {METHODS}, got {method!r}")
    names = sorted(param_distributions)
    dists = [param_distributions[n] for n in names]
    n = max(1, int(n_samples))
    if not names:
        return SampleDesign([], [], np.zeros((1, 0)), int(seed), method)
    rng = np.random.default_rng(int(seed))
    if method == 'mc':
        u = rng.random((n, len(names)))
    else:
        u = (np.argsort(rng.random((n, len(names))), axis=0) + rng.random((n, len(names)))) / n
    u = np.clip(u, 1e-12, 1 - 1e-12)
    values = np.column_stack([_inverse_cdf(d, u[:, j]) for j, d in enumerate(dists)])
    return SampleDesign(names, dists, values, int(seed), method)
