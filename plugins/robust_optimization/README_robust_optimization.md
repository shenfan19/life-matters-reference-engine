# Robust Optimization plugin

Optimization under parameter uncertainty, and the robustness of a Pareto front. Built on `uq_core` of the [uncertainty_analysis](../uncertainty_analysis/README_uncertainty_analysis.md) plugin, which must be present. The engine's own optimizer is not changed: with `optimization.mc.runs` it still averages objectives and constraints over independent draws per candidate.

## Robust optimization

NSGA-II, the engine's backend, on a robust objective:

- Every candidate is evaluated on the same sample design, so candidates are compared on the same parameter values.
- Each objective is reduced over the samples by its own aggregate: `mean`, `median`, `worst:q` or `cvar:q`. For a maximized objective, `worst:0.1` is the value that 90 % of the samples reach or exceed.
- Constraints are reduced by their mean, as the engine's optimizer does, unless `chance_alpha` is given. Then constraint `j` must hold in at least the share `1 - alpha_j` of the samples.

## Front robustness

Re-evaluates a set of candidates, typically a Pareto front, on one large design. Per candidate:

- `pareto_probability`: the share of samples in which it is feasible and no feasible candidate of the set dominates it.
- The quantiles of every objective, in the model's own sign.
- The probability that every constraint holds, and that all hold together.

With two objectives, `attainment` gives the empirical attainment surfaces at the requested levels: the level 0.5 surface is the median front, 0.1 an optimistic and 0.9 a pessimistic one, each as staircase corners.

## Page

The plugin has a page in the GUI, the Robust Pareto button on the left strip, with two tabs for the model selected in the tree.

- Front robustness: re-runs the saved front of the model, the front of the last robust search, or both together, on one design. A chart places every regimen at its median outcome on two objectives, with whiskers from 10 % to 90 % that can be switched off, colored by its probability of being Pareto-optimal, circles for the saved front and diamonds for the robust search. With two objectives the 10 %, 50 % and 90 % attainment surfaces are drawn. With more, two pickers choose the axes, by default the two objectives that differ most across the regimens. A table below lists every regimen with its probabilities, objective quantiles and decision values, sortable by column.
- Robust search: per objective an aggregate, per constraint a choice between its mean and a chance level, population, generations and sample count, with the number of simulations this costs. The result lists the front found, and one button compares it with the saved front in the first tab.

The page loads the shared helpers and look from the uncertainty_analysis plugin's page folder.

## Endpoints

`POST /api/plugins/robust_optimization/<endpoint>` with `{"inputs": {...}}`. `model` is a path relative to `models/`.

| Endpoint | Inputs | Returns |
| --- | --- | --- |
| `optimize` | `model`, `override`, `n_samples` (30), `seed` (0), `design` (`mc` or `lhs`), `aggregate` (one spec or one per objective, default `mean`), `chance_alpha` (one level, or one per constraint with `null` for a constraint kept on its mean) | The optimizer's result shape, `pareto_front` with `x` and aggregated `f`, plus `robust` with the settings and the design |
| `front_robustness` | `model`, `override`, `front` (decision vectors; default: the model's saved `optimization.results.pareto_front`), `n_samples` (200), `seed`, `design`, `levels` (0.1, 0.5, 0.9) | `candidates` as above, `attainment` with two objectives |

Both endpoints answer `success: true`, or `success: false` with an `error`. `n_samples` is capped at 5000.

The algorithm settings, population size, generations and seed, come from the model's `optimization.algorithm`, or from `override.algorithm`.

## Cost

A robust search runs `population_size × n_generations × n_samples` simulations; a front analysis runs `front size × n_samples`.

## Tests

`test_verification/test_plugin_uncertainty.py`.
