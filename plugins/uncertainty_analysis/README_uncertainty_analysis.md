# Uncertainty Analysis plugin

Evaluates one regimen of a model under the distributions of its uncertain parameters and reports how its objectives and constraints spread. Its Python core, `uq_core`, is the interface the [robust_optimization](../robust_optimization/README_robust_optimization.md) plugin builds on.

## What counts as uncertain

Every `parameter` whose value is a distribution string, `normal(μ, σ)`, `uniform(a, b)` or `lognormal(μ, σ)`, the same ones the engine's Monte Carlo samples ([docs/mc.md](../../docs/mc.md)). The problem itself, objectives, constraints, decision dimensions and simulation window, is read from the model's `optimization:` block, with an optional override merged in, exactly as the optimizer reads it (`reference_engine/src/optimizer_problem.py`).

## Sample design

A design is the table of parameter values each run uses, drawn once from a seed. Every candidate evaluated on the same design sees the same values, so two candidates are compared on the same draws rather than on independent noise (common random numbers).

| `design` | Sampling |
| --- | --- |
| `mc` | Each value drawn independently |
| `lhs` | Latin hypercube: each parameter's probability range is cut into `n_samples` equal strata, each used once |

## Page

The plugin has a page in the GUI, the Uncertainty button on the left strip. It works on the model selected in the tree.

- Left: the uncertain parameters, and one input per decision dimension, set to the startpoint. A list loads any regimen of the model's saved Pareto front.
- Top: sample count, design and seed, then Run.
- Right: one card per objective, a histogram of its values over the samples with the median, the mean and the 5 % to 95 % range, and one card per constraint with the share of samples in which it holds and a histogram of the amount by which it is exceeded, violations stacked in red.

The page files are in `dist/`. `uq_page.js` and `uq_page.css` hold the helpers and the look shared with the robust_optimization page, which loads them from this plugin.

## Endpoints

`POST /api/plugins/uncertainty_analysis/<endpoint>` with `{"inputs": {...}}`.

| Endpoint | Inputs | Returns |
| --- | --- | --- |
| `parameters` | `model` | The uncertain parameters and their distributions |
| `info` | `model`, `override` | What a page needs to set up a run: the decision dimensions with bounds, or the named choices of a time, day or date dimension, the objectives, constraints, uncertain parameters, the startpoint as a decision vector, the saved Pareto front and the algorithm settings |
| `evaluate` | `model`, `x` (default: the startpoint as written), `n_samples` (200), `seed` (0), `design` (`mc`), `override` | Per objective: mean, standard deviation, min, max and the 5, 10, 50, 90, 95 % quantiles, in the model's own sign, with the value of every sample. Per constraint: the probability that it holds and the spread of its violation, with every sample. The parameter values of every sample |

`model` is a path relative to `models/`. Every endpoint answers `success: true`, or `success: false` with an `error` the page shows, for example when the model has no `optimization:` block. `n_samples` is capped at 5000.

## Python interface

```python
sys.path.insert(0, 'plugins/uncertainty_analysis')
from uq_core import load_problem, make_design, evaluate_ensemble, default_x, stats

problem = load_problem(ctx.fetch_model, 'path/to/model.yaml', override=None)
design = make_design(problem.param_distributions, n_samples=200, seed=7, method='lhs')
F, G = evaluate_ensemble(problem, default_x(problem), design)
```

- `F` is `(n_samples, n_obj)` in minimized form: for every objective a larger value is worse. `G` is `(n_samples, n_con)`, with `G > 0` a violation.
- `stats.aggregate(values, spec)` reduces a sample of minimized values: `mean`, `median`, `worst:q` (the value only the worst share `q` exceeds) or `cvar:q` (the mean of that worst share).
- `stats.satisfaction_probability(G)`, `stats.summary(values)`, `stats.nondominated_mask(F)`, `stats.pareto_probability(F3, feasible)` and `stats.attainment_surface_2d(F3, level)` work on plain arrays and import nothing from the engine.
- `describe_problem(problem)` gives the plain description the `info` endpoint returns.
- `uq_core.INTERFACE_VERSION` names the version of this interface.

## Tests

`test_verification/test_plugin_uncertainty.py`.
