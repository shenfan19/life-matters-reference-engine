"""Regression test for the uncertainty_analysis and robust_optimization plugins.

The statistics are checked on hand-made arrays. The ensemble, the robust search and the
front analysis run on a toy model written to a temporary models directory, whose outcome
is known in closed form: one dose pulse adds dose * k to `benefit` and dose^2 / 10 to
`harm`, with k uncertain.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from reference_engine.src.reference_engine import ReferenceEngine  # noqa: E402,F401

# See test_plugin_framework.py for why reference_engine/src goes in after the package import.
sys.path.insert(0, str(ROOT / 'reference_engine' / 'src'))
sys.path.insert(0, str(ROOT / 'reference_engine'))
sys.path.insert(0, str(ROOT / 'plugins' / 'uncertainty_analysis'))
sys.path.insert(0, str(ROOT / 'plugins' / 'robust_optimization'))
from src.loader_engine import LoaderEngine  # noqa: E402
from src.plugin_context import PluginContext  # noqa: E402
from uq_core import default_x, evaluate_ensemble, load_problem, make_design, stats  # noqa: E402
from robust_core import front_robustness, robust_optimize  # noqa: E402

TOY = """metadata:
  name: toy_uncertain_dose
  lm_format_version: "1.0"
  description:
    problem: Toy model for the uncertainty plugins.
    result: One dose pulse adds dose * k to benefit and dose squared over ten to harm.
    limitations: Engine test only.
  tags: [test]
variables:
  benefit:
    type: state
    value: 0.0
    unit: score
    description: Benefit of the dose.
  harm:
    type: state
    value: 0.0
    unit: score
    description: Harm of the dose.
  dose:
    type: input
    value: 0.0
    unit: mg
    description: One-time dose.
  k:
    type: parameter
    value: "normal(1.0, 0.2)"
    unit: "1"
    bounds: [0.2, 2.0]
    description: Uncertain response per mg.
equations:
  response:
    description: Dose pulse response.
    step_unit: day
    dynamics:
      benefit: "benefit + dose * k"
      harm: "harm + dose * dose * 0.1"
    priority: 5
simulation:
  step_size:
    value: 1
    unit: day
  start_date: "2026-01-01"
  end_date: "2026-01-02"
optimization:
  method: nsga2
  objectives:
  - variable: benefit
    metric: final
    direction: maximize
  - variable: harm
    metric: final
    direction: minimize
  constraints:
  - variable: benefit
    metric: final
    condition: "<= 8"
  startpoint:
    regimens:
    - variable: dose
      time_start: "00:00"
      time_end: "00:00"
      value: 5.0
      date_range: ["2026-01-01", "2026-01-01"]
      label: "Dose"
      optimize:
        value: [0.0, 10.0]
  algorithm:
    population_size: 12
    n_generations: 6
    seed: 3
references: ["TEST"]
"""


@pytest.fixture(scope='module')
def ctx(tmp_path_factory):
    d = tmp_path_factory.mktemp('models')
    (d / 'toy_uncertain_dose.yaml').write_text(TOY, encoding='utf-8')
    return PluginContext(loader=LoaderEngine(models_directory=str(d)))


@pytest.fixture(scope='module')
def problem(ctx):
    return load_problem(ctx.fetch_model, 'toy_uncertain_dose.yaml')


# ── statistics ──────────────────────────────────────────────────────────────

def test_aggregates_on_known_values():
    v = np.arange(1, 11, dtype=float)
    assert stats.aggregate(v, 'mean') == 5.5
    assert stats.aggregate(v, 'median') == 5.5
    assert stats.aggregate(v, 'cvar:0.2') == 9.5
    assert stats.aggregate(v, 'worst:0.1') == pytest.approx(np.quantile(v, 0.9))
    with pytest.raises(ValueError):
        stats.aggregate(v, 'cvar:0')


def test_satisfaction_probability_and_summary():
    G = np.array([[-1.0, 1.0], [0.0, 2.0], [1.0, -3.0], [-2.0, -1.0]])
    assert stats.satisfaction_probability(G) == [0.75, 0.5]
    s = stats.summary([1.0, 2.0, 3.0])
    assert s['mean'] == 2.0 and s['q50'] == 2.0 and s['min'] == 1.0


def test_nondominated_and_pareto_probability():
    F = np.array([[1.0, 3.0], [2.0, 2.0], [3.0, 3.0]])
    assert stats.nondominated_mask(F).tolist() == [True, True, False]
    F3 = np.stack([F, np.array([[1.0, 3.0], [4.0, 4.0], [0.5, 5.0]])])
    assert stats.pareto_probability(F3) == [1.0, 0.5, 0.5]
    feasible = np.array([[True, True, True], [False, True, True]])
    assert stats.pareto_probability(F3, feasible) == [0.5, 1.0, 0.5]


def test_attainment_levels_are_nested():
    rng = np.random.default_rng(0)
    base = np.array([[1.0, 4.0], [2.0, 2.0], [4.0, 1.0]])
    F3 = base[None, :, :] + rng.normal(0, 0.3, (50, 3, 2))
    lo, mid, hi = (stats.attainment_surface_2d(F3, lv) for lv in (0.1, 0.5, 0.9))

    def y_at(surface, x):
        ys = [b for a, b in surface if a <= x]
        return min(ys) if ys else np.inf

    for x in (1.5, 2.5, 4.5):
        assert y_at(lo, x) <= y_at(mid, x) <= y_at(hi, x)


# ── design ──────────────────────────────────────────────────────────────────

def test_design_is_reproducible_and_lhs_is_stratified():
    a = make_design({'k': 'normal(1, 0.2)', 'm': 'uniform(0, 1)'}, 10, seed=5, method='lhs')
    b = make_design({'k': 'normal(1, 0.2)', 'm': 'uniform(0, 1)'}, 10, seed=5, method='lhs')
    assert np.array_equal(a.values, b.values)
    m = a.values[:, a.names.index('m')]
    assert sorted(np.floor(m * 10).astype(int).tolist()) == list(range(10))
    empty = make_design({}, 50, seed=1)
    assert empty.n_samples == 1 and empty.names == []


# ── ensemble on the toy model ───────────────────────────────────────────────

def test_ensemble_matches_closed_form(problem):
    design = make_design(problem.param_distributions, 40, seed=2, method='mc')
    assert design.names == ['k']
    x = [6.0]
    F, G = evaluate_ensemble(problem, x, design)
    k = design.values[:, 0]
    assert F.shape == (40, 2) and G.shape == (40, 1)
    assert np.allclose(-F[:, 0], 6.0 * k)
    assert np.allclose(F[:, 1], 3.6)
    assert np.allclose(G[:, 0], 6.0 * k - 8.0)
    F2, _ = evaluate_ensemble(problem, x, design)
    assert np.array_equal(F, F2)


def test_default_x_is_the_startpoint(problem):
    assert default_x(problem) == [5.0]


def test_chance_constraint_holds_on_the_front(problem):
    design = make_design(problem.param_distributions, 40, seed=4, method='lhs')
    res = robust_optimize(problem, design, aggregate=['mean', 'mean'], chance_alpha=0.1)
    assert res['success'] and res['pareto_front']
    for p in res['pareto_front']:
        _, G = evaluate_ensemble(problem, p['x'], design)
        assert stats.satisfaction_probability(G)[0] >= 0.9
    assert res['robust']['chance_alpha'] == [0.1]


def test_front_robustness_report(problem):
    design = make_design(problem.param_distributions, 60, seed=6, method='mc')
    xs = [[2.0], [4.0], [6.0]]
    out = front_robustness(problem, xs, design)
    assert len(out['candidates']) == 3
    for c in out['candidates']:
        assert 0.0 <= c['pareto_probability'] <= 1.0
        assert c['objectives'][0]['q10'] <= c['objectives'][0]['q50'] <= c['objectives'][0]['q90']
    assert out['candidates'][0]['constraint_probability'] == [1.0]
    assert [a['level'] for a in out['attainment']] == [0.1, 0.5, 0.9]


# ── plugin endpoints ────────────────────────────────────────────────────────

def test_endpoints(ctx):
    import importlib.util

    def load(name, cls):
        spec = importlib.util.spec_from_file_location(f'{name}_backend', ROOT / 'plugins' / name / 'backend.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return getattr(mod, cls)(ctx)

    ua = load('uncertainty_analysis', 'UncertaintyAnalysis')
    assert ua.endpoint_parameters({'model': 'toy_uncertain_dose.yaml'})['parameters'] == [
        {'name': 'k', 'distribution': 'normal(1.0, 0.2)'}]
    ev = ua.endpoint_evaluate({'model': 'toy_uncertain_dose.yaml', 'n_samples': 50, 'seed': 1, 'design': 'lhs'})
    assert ev['x'] == [5.0]
    assert ev['objectives'][0]['summary']['mean'] == pytest.approx(5.0, abs=0.1)
    assert 0.0 <= ev['constraints'][0]['satisfaction_probability'] <= 1.0

    ro = load('robust_optimization', 'RobustOptimization')
    fr = ro.endpoint_front_robustness({'model': 'toy_uncertain_dose.yaml', 'front': [[3.0], [7.0]], 'n_samples': 30})
    assert len(fr['candidates']) == 2
    bad = ro.run({'params': {'model': 'toy_uncertain_dose.yaml', 'action': 'front_robustness'}})
    assert 'error' in bad


def test_page_endpoints(ctx, problem):
    import importlib.util

    def load(name, cls):
        spec = importlib.util.spec_from_file_location(f'{name}_backend_p', ROOT / 'plugins' / name / 'backend.py')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return getattr(mod, cls)(ctx)

    ua = load('uncertainty_analysis', 'UncertaintyAnalysis')
    info = ua.endpoint_info({'model': 'toy_uncertain_dose.yaml'})
    assert info['success'] and info['default_x'] == [5.0] and info['saved_front'] == []
    assert info['dims'][0]['kind'] == 'value' and info['dims'][0]['hi'] == 10.0
    assert info['parameters'] == [{'name': 'k', 'distribution': 'normal(1.0, 0.2)'}]
    ev = ua.endpoint_evaluate({'model': 'toy_uncertain_dose.yaml', 'n_samples': 20, 'x': [6.0]})
    assert len(ev['objectives'][0]['values']) == 20 and len(ev['parameter_values']['k']) == 20
    assert np.allclose(ev['objectives'][0]['values'], 6.0 * np.array(ev['parameter_values']['k']))
    missing = ua.endpoint_info({'model': 'no_such_model.yaml'})
    assert missing['success'] is False and missing['error']
    assert ua.endpoint_evaluate({'model': 'toy_uncertain_dose.yaml', 'n_samples': 0})['success'] is False

    ro = load('robust_optimization', 'RobustOptimization')
    assert ro.endpoint_front_robustness({'model': 'toy_uncertain_dose.yaml'})['success'] is False


def test_chance_level_none_keeps_the_mean(problem):
    from robust_core import robust_objective
    design = make_design(problem.param_distributions, 30, seed=8, method='lhs')
    f_mean, g_mean = robust_objective(problem, design)([7.0])
    f_none, g_none = robust_objective(problem, design, chance_alpha=[None])([7.0])
    assert g_mean == g_none and f_mean == f_none
