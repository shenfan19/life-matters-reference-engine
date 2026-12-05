"""Uncertainty analysis core: the Python interface other plugins build on.

    from uq_core import load_problem, make_design, evaluate_ensemble, stats

    problem = load_problem(ctx.fetch_model, 'path/to/model.yaml')
    design = make_design(problem.param_distributions, n_samples=200, seed=7, method='lhs')
    F, G = evaluate_ensemble(problem, x, design)   # F minimized, G > 0 violated
    stats.aggregate(F[:, 0], 'cvar:0.1')

A plugin that imports it puts plugins/uncertainty_analysis on sys.path first.
"""

from . import stats
from .design import METHODS, SampleDesign, make_design
from .ensemble import ProblemError, default_x, evaluate_ensemble, load_problem
from .describe import describe_problem

INTERFACE_VERSION = '0.2'

__all__ = ['stats', 'METHODS', 'SampleDesign', 'make_design', 'ProblemError', 'default_x',
           'evaluate_ensemble', 'load_problem', 'describe_problem', 'INTERFACE_VERSION']
