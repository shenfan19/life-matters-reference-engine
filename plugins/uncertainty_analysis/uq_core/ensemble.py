"""Running one candidate of an optimization problem over every row of a sample design."""

from typing import Dict, List, Optional, Tuple

import numpy as np

from src.mc_utils import apply_parameter_sampling, clone_model
from src.optimizer_eval import _run_sim, _eval_F, _eval_G
from src.optimizer_problem import OptProblem, ProblemError, build_problem

from .design import SampleDesign


def load_problem(fetch_model, path: str, override: Optional[Dict] = None) -> OptProblem:
    """The OptProblem of the model at `path`, read through `fetch_model(path) -> ModelStructure`."""
    model = fetch_model(path)
    return build_problem(model, override, model_name=path)


def default_x(problem: OptProblem) -> List[float]:
    """The decision vector of the startpoint as the model writes it."""
    x = []
    for spec in problem.var_specs:
        e = spec['entry']
        if spec['kind'] == 'value':
            x.append(float(np.clip(float(e.get('value', spec['lo'])), spec['lo'], spec['hi'])))
        elif spec['kind'] in ('time_start', 'time_end'):
            from src.schedule_runner import resolve_time_interval
            current = resolve_time_interval(e)[0 if spec['kind'] == 'time_start' else 1]
            x.append(float(spec['slots'].index(current)) if current in spec['slots'] else 0.0)
        elif spec['kind'] == 'days':
            days = e.get('days')
            x.append(float(spec['patterns'].index(list(days))) if days and list(days) in spec['patterns'] else 0.0)
        else:
            x.append(0.0)
    return x


def evaluate_ensemble(problem: OptProblem, x, design: SampleDesign) -> Tuple[np.ndarray, np.ndarray]:
    """Run candidate x once per design row.

    Returns F (n_samples, n_obj) in minimized form and G (n_samples, n_con). Every
    candidate evaluated on the same design sees the same parameter values.
    """
    events_map = problem.build_events(np.asarray(x, dtype=float))
    F_rows, G_rows = [], []
    for i in range(design.n_samples):
        m = clone_model(problem.base_model)
        if design.names:
            apply_parameter_sampling(m, design.row(i), rng=None)
        hist = _run_sim(m, events_map, problem.step_size, problem.total_steps,
                        problem.sim_start_date, solver_id=problem.solver.id)
        F_rows.append(_eval_F(hist, problem.objectives))
        G_rows.append(_eval_G(hist, problem.constraints) if problem.n_con else [])
    return np.array(F_rows, dtype=float), np.array(G_rows, dtype=float).reshape(design.n_samples, problem.n_con)


__all__ = ['load_problem', 'default_x', 'evaluate_ensemble', 'ProblemError']
