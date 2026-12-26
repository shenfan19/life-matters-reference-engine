# 0187 — The Virtual Human Tool: Presets, Runs and Verdicts

**Date**: 2026-12-26
**Status**: 🚧 partially implemented — the core, the command line and the P group judge; the page and the S and D groups pending
**Builds on**: ADR 0185 (one core, three shells), ADR 0186 of the model library (acceptance criteria)

---

## Background

ADR 0185 settled where the pieces of the virtual human live: the body only in the model library, one core with three shells over it, no second shell around the Sim CLI, indicators as the acceptance scenarios of the pack. It said almost nothing about how the thing is used. Of the three requirements the tool exists for — that importing a body upstream be easy, that looking at a simulation be easy, and that getting results out be easy, for a person working by hand and for an agent comparing versions — only one sentence reached that ADR: that the page shows a checkup sheet, curves and a paired comparison. That is not a design, and nothing was built.

The first acceptance round showed what the lack costs. Two acceptance roles reported opposite conclusions about the same readout under energy-neutral compensation, because each compensated by a different formula, and nothing anywhere recorded which body version and which input set a conclusion was about. The conclusions could not be compared, and the round had to rule the question open.

## Decision

**1. Three objects, one for each requirement.** The requirements become named things that can be referred to, not regions of a page.

- A **preset** says who the body is: which components are included, which reference individual (sex, age, initial values), and the template of the input schedule. This is the upstream import.
- A **run** is one simulation, landing as a directory with an id. This is what is looked at.
- A **verdict** is a run judged against the expectations: a table of what passes. This is what leaves.

**2. The page does not simulate; it reads a run.** Every simulation — clicked on the page, typed at the command line, or made by CI — lands as a run first, and the page is a viewer of runs. Otherwise the page keeps one set of numbers and the scripts another, and the two are never comparable, which is exactly what the first round ran into.

**3. The run directory is a contract.**

```
<run root>/<run_id>/
  manifest.json    the preset, the component set, the inputs, the step, the days,
                   the engine commit, the model library commit, the sha256 of each
                   component file, the vh_core version, the start time, the duration
  readouts.csv     a long table: day, var, value
  panel.json       the readouts at the end
  verdict.json     the judgement, when judge has run
  verdict.md       the same content for a reader, generated from it
```

`run_id` is the preset name, the date, and the first eight characters of the sha256 of the manifest. Two runs with the same id had the same inputs and the same body, so their numbers may be compared directly; different ids mean the manifests are read first. An agent reading a verdict can always answer which version of the body it is a verdict about.

**4. Six commands, six endpoints, the same names and the same parameters.** As `plugins/game_bridge/backend.py` already does, each is one function behind two shells: `presets`, `run <preset>`, `read <run_id>`, `judge <run_id>`, `diff <run_a> <run_b>`, `runs`. Anything done on the page corresponds to a command that reproduces it, and anything an agent runs can be opened on the page. `diff` reports the difference in the numbers and the change in the judgement: what newly passes, what newly fails, what is unchanged.

**5. A preset is a new small YAML file, not a system file of the game bridge.** A system file says which models compose; a preset also has to name the reference individual and the template of the input schedule, which a system file does not carry. This settles the third open item of ADR 0185.

**6. Curves show the difference from the reference state by default**, not two absolute curves, because the discipline of the virtual human is that every change is a deviation from the reference state. The checkup sheet carries, above it, one line for each of the three requirements and whether it passes.

**7. Runs land in the engine's `output/vh_runs/`; verdicts are copied out.** The readout tables are large and disposable, so they sit beside the other CLI output, already untracked. `verdict.json` and `verdict.md` are small and worth keeping, and are copied into the project's internal home, so a verdict of today can be compared with one of last month.

**8. Acceptance on a pack build is the P and D groups; the S group is a separate run.** The resting panel and the disease panel are cheap enough to run whenever a pack is built, and a pack that fails them is not written. The sensitivity matrix sweeps every input over its range and takes about a minute, so it is `judge --full`, run deliberately and in CI, not on every build. This settles the first open item of ADR 0185.

**9. The expectations become machine-readable YAML in the model library**, beside `anchors_spec.yaml`: the intervals, the clinically distinguishable thresholds and the source of each of the 44 P cards, 29 S cards and 9 D cards. They are written as prose today, which no verdict code can read.

**10. Where a card gives no interval for one sex, the other's is used, and the row says so.**
The expectation files give a female interval only where the literature reports one
that differs, and mean the rest to carry over. A judge that instead treats a missing
interval as nothing to judge leaves most of the female panel unjudged and reports it
as passing, which is the worst thing an acceptance tool can do. So it carries over and
marks the row. For body composition and metabolic rate a carried-over interval is a
hole in the expectations rather than a verdict on the body, and the mark is what makes
the difference legible.

**11. A conservation check is written over a window of the series, in a small language.**
A bare name is the readout as a series over the window, `delta_x` is its change across
the window, `drift(x)` the same, `sum(e)` a sum over it, with `days` and `step`
available; arithmetic is element by element. The result is reduced to one number to be
compared: the largest magnitude for an absolute bound, the end of the window for a
ratio. A check judged from the end value alone would silently collapse a sum to a
single step. A check whose expectation is prose rather than an expression is reported
as a gap naming the prose, never as a pass.

## Consequences

- The order of work is the core and the command line first, then the page, because a page written before the run contract has been used in anger would be rewritten.
- The acceptance scripts of the first round, which live as untracked backups outside both repositories and print to a terminal, are replaced by `vh_core` plus presets. Their results stop being comparable only by hand.
- A person and an agent look at the same artifact. The question "does the virtual human pass right now" gets one answer from one place, which it has not had.

## What the first implementation found

Building it was itself a test of the design, and three things came out of the first
runs that the hand-written scripts had not shown.

- The run directory lives outside the model library, where a bare `references/...`
  import is not an explicit path. The scenario a run is made from writes its imports
  as rooted paths instead (ADR 0178). No earlier script met this, because the earlier
  scenarios were written inside the library, which is the arrangement ADR 0185 ends.
- The female reference individual was not in energy balance: without the maintenance
  intake the library states for it, `energy_balance` sat at +318 kcal/day against the
  male's −1. With the intake it is +25, still over the 5 kcal/day rule of ADR 0186
  point 8, so that figure is itself not right.
- `P16`, one of the written exceptions of the first acceptance round, now passes:
  `gfr_effective / gfr` is 0.99963 where the round measured 1.024. The patch that
  aligned the centre point of the protein term closed it.

## Open items

- Whether a verdict copied into the internal home is also published with the public reports is not decided.
- The treatment input hooks of the D group still do not exist in the components (ADR 0185), so the treatment side cannot be an acceptance scenario yet.
