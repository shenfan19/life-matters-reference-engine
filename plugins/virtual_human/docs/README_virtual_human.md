# Virtual Human

Runs the virtual human of the model library and judges it against the library's own
expectations. Decided in ADR 0185 (where the pieces live) and ADR 0187 (how it is
used); the acceptance criteria themselves are ADR 0186 of the model library.

## What it is made of

    vh_core/assembly.py   assembling a body from components and advancing it.
                          The only file that imports the stability ladder of the
                          library, and the only one that knows the component names.
    vh_core/presets.py    a preset: which components, which reference individual,
                          what the inputs do.
    vh_core/runs.py       a run: the directory contract and the run id.
    vh_core/simulate.py   preset -> run.
    vh_core/judge.py      run + expectations -> verdict.
    vh_core/diff.py       two runs -> what moved, and what newly passes or fails.
    backend.py            the endpoints and the command line, two shells over that core.
    presets/              the presets this engine has.

No physiological equation or coefficient appears anywhere in here. A readout named
on a page is a variable of a component; the body is the model library's (ADR 0185
point 1).

## Using it

Set the model library, then:

    python plugins/virtual_human/backend.py presets
    python plugins/virtual_human/backend.py run ref_male_35
    python plugins/virtual_human/backend.py runs
    python plugins/virtual_human/backend.py read <run_id> --vars body_weight crp
    python plugins/virtual_human/backend.py judge <run_id>
    python plugins/virtual_human/backend.py diff <run_a> <run_b> --top 20

Add `--json` to any of them to get what the endpoint of the same name returns. Each
command is one function with two shells; neither shells out to `cli/main.py`.

## A run

Every simulation lands as a run before anything looks at it, so a page and a script
cannot drift apart:

    output/vh_runs/<run_id>/
      manifest.json   identity (what decides the numbers) and provenance (when it ran)
      scenario.yaml   the LM file this run was made from
      readouts.csv    plan, day, var, value
      panel.json      per plan: start, panel day, end, drift
      verdict.json    the judgement, once judge has run
      verdict.md      the same, for a reader

`run_id` is the preset, the date, and the first eight characters of the sha256 of
the identity half. Two runs with the same id had the same body and the same inputs;
two with different ids are read manifest-first. The identity carries the engine and
library commits and the sha256 of every component file, so a verdict always says
which version of the body it is about.

A run holds one plan or many: a sweep of one input over a dozen amplitudes, or the
natural course and the withdrawal of one illness, is one run with that many plans.

## Judging

`judge` reads the expectation files of the library — `vh_expect_p.yaml` and its S and
D siblings — and writes `verdict.json` and `verdict.md` into the run. A check comes
back as `pass`, `fail`, `marginal` (outside the interval by less than the clinically
distinguishable bound, so recorded but not counted against the requirement), `gap`
(the components have no such variable) or `no_interval`.

Three things about it are worth knowing before reading a verdict.

- **A card that gives no female interval is judged against the male one**, because
  that is what the expectation file means by carrying it over, and the row then says
  `interval carried over from male`. For body composition and metabolic rate a
  carried-over interval is a hole in the expectations, not a verdict on the body.
- **A criterion written as a drift from the reference value** is measured against the
  converged value of an empty run of the same body, same days, same step — never
  against the value a component declares, which is where the body starts and not
  where it settles. `judge` makes or reuses that baseline run itself.
- **A conservation check is evaluated over a window of the series**, not at the end
  value. The small language is a bare name for the readout as a series, `delta_x` for
  its change over the window, `drift(x)` for the same, `sum(e)`, `days` and `step`;
  arithmetic is element by element, and the result is reduced to the largest magnitude
  for an absolute bound and to the end of the window for a ratio.

## What is not here yet

- The page. The order of work (ADR 0187) is the core and the command line first.
- The S and D groups. P judges one run; S sweeps 29 inputs and D runs staged courses,
  so each judges many plans of one run. The contract has the room — `readouts.csv`
  carries a plan column and the panel is keyed by plan — and the code is not written.
- Copying a verdict out into the project's internal home works through
  `VH_VERDICT_PATH`; with no such path set, the run directory keeps the only copy.
