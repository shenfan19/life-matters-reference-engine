"""
LifeMatters Optimizer Engine.

YAML-driven optimizer: reads model.optimizer block and runs NSGA-II or scipy.
All optimization parameters (objectives, constraints, regimen, algorithm) come
from the YAML file — no hardcoded targets or search spaces.

Replaces the former optimizer_engine.py (hardcoded grid/GA approach, deleted
in refactor 2026-05-02). Entry point: run_optimizer().

Split across five files by responsibility (task: code-trust-verification-infra
task7) — this file keeps only the main flow:
  optimizer_parsing.py   — time-window/condition string parsing helpers
  optimizer_problem.py   — the problem the optimization: block describes
                            (decision dimensions, regimen decoding, window, MC)
  optimizer_eval.py       — simulation execution + objective/constraint evaluation
  optimizer_backends.py   — the two algorithm backends (NSGA-II, scipy)
  optimizer_engine.py     — run_optimizer() itself, with its evaluate closure
"""

import numpy as np
from typing import Dict, Any, List, Optional, Tuple

from .optimizer_eval import _run_sim, _eval_F, _eval_G
from .optimizer_backends import _run_nsga2, _run_scipy
from .optimizer_problem import build_problem, ProblemError


# ── main entry ─────────────────────────────────────────────────────────────────

def run_optimizer(engine, model_name: str,
                  folder: Optional[str] = None, progress_callback=None,
                  optimizer_override: Optional[Dict] = None,
                  log_cb=None, model_data: Optional[Dict] = None) -> Dict[str, Any]:
    """
    Run the optimizer defined in YAML optimization: block.
    Returns {success, method, objectives, pareto_front, best_x, best_f, n_solutions}.
    pareto_front is a list of {x: [...], f: [...]} dicts (raw, not sign-flipped).

    optimizer_override: if provided, merges into the YAML optimization: block (GUI overrides YAML).
    Decision variables are defined in optimization.startpoint.regimens (entries with optimize: sub-block).
    model_data: the model itself, such as a composition of models (ADR 0174), instead of the file model_name.
    """
    # ── load model ────────────────────────────────────────────────────────────
    loaded = (engine.load_model_data(model_data, model_name) if model_data is not None
              else engine.load_models([model_name], folder))
    if not loaded:
        return {"success": False, "error": engine.loader.last_error or f"Cannot load model: {model_name}"}

    base_model = engine.current_model
    try:
        problem = build_problem(base_model, optimizer_override, log_cb=log_cb, model_name=model_name)
    except ProblemError as e:
        return {"success": False, "error": str(e)}

    from .mc_utils import apply_parameter_sampling, clone_model
    objectives = problem.objectives
    constraints = problem.constraints
    _build_regimen_events = problem.build_events
    param_distributions = problem.param_distributions
    mc_runs = problem.mc_runs
    step_size = problem.step_size
    total_steps = problem.total_steps
    sim_start_date = problem.sim_start_date
    solver = problem.solver
    n_var, n_obj, n_con = problem.n_var, problem.n_obj, problem.n_con
    bounds_lo, bounds_hi = problem.bounds_lo, problem.bounds_hi
    pop_size, n_gen, seed, method_raw = problem.pop_size, problem.n_gen, problem.seed, problem.method
    mc_seed = problem.mc_seed

    # ── evaluation function ───────────────────────────────────────────────────
    rng_master = np.random.default_rng(mc_seed)

    def _clone(m):
        return clone_model(m)

    def evaluate(x: np.ndarray) -> Tuple[List[float], List[float]]:
        """Return (F_mean, G_mean) averaged over mc_runs."""
        events_map = _build_regimen_events(x)
        F_accum = np.zeros(n_obj)
        G_accum = np.zeros(max(n_con, 1))

        for _ in range(mc_runs):
            m = _clone(base_model)
            if param_distributions:
                run_rng = np.random.default_rng(int(rng_master.integers(0, 2**31)))
                apply_parameter_sampling(m, param_distributions, rng=run_rng)
            hist = _run_sim(m, events_map, step_size, total_steps, sim_start_date, solver_id=solver.id)
            F_accum += np.array(_eval_F(hist, objectives))
            if n_con:
                G_accum += np.array(_eval_G(hist, constraints))

        F_mean = (F_accum / mc_runs).tolist()
        G_mean = (G_accum / mc_runs).tolist() if n_con else []
        return F_mean, G_mean

    warm_x = problem.warm_x

    # ── run optimizer ─────────────────────────────────────────────────────────
    if n_obj >= 2 or method_raw in ('nsga2', 'nsga-ii', 'moea/d'):
        result = _run_nsga2(evaluate, n_var, n_obj, n_con, bounds_lo, bounds_hi,
                            pop_size, n_gen, seed, objectives,
                            progress_callback=progress_callback, warm_x=warm_x)
    elif method_raw in ('l-bfgs-b', 'l_bfgs_b'):
        result = _run_scipy(evaluate, n_var, n_obj, n_con, bounds_lo, bounds_hi, objectives,
                            method='L-BFGS-B', progress_callback=progress_callback)
    elif method_raw == 'nelder-mead':
        result = _run_scipy(evaluate, n_var, n_obj, n_con, bounds_lo, bounds_hi, objectives,
                            method='Nelder-Mead', progress_callback=progress_callback)
    else:
        result = _run_nsga2(evaluate, n_var, n_obj, n_con, bounds_lo, bounds_hi,
                            pop_size, n_gen, seed, objectives, progress_callback=progress_callback)

    # T1 value_step: the raw x recorded by the backend is the algorithm's
    # continuous internal vector (same as every other tier), not the snapped
    # value _build_regimen_events used to run the simulation — without this,
    # pareto_front/best_x would still show the pre-snap decimals evaluate()
    # never actually simulated. Snap here so recorded x matches simulated x.
    if problem.has_stepped() and result.get('success'):
        for p in result.get('pareto_front', []):
            if 'x' in p:
                p['x'] = problem.snap_x(p['x'])
        if result.get('best_x'):
            result['best_x'] = problem.snap_x(result['best_x'])

    result['objectives'] = objectives
    result['regimen_variable'] = problem.reg_variable
    result['regimen_event_labels'] = [e.get('label', f'Event {i+1}') for i, e in enumerate(problem.reg_events)]
    result['decision_var_labels'] = problem.decision_var_labels
    result['time_hours'] = problem.time_hours
    result['solver'] = solver.info()
    return result
