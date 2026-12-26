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

## Sweeping, and the S group

    python plugins/virtual_human/backend.py sweep              # every card, about 17 s
    python plugins/virtual_human/backend.py sweep S05 S13       # a few cards
    python plugins/virtual_human/backend.py sweep --sex female

One input over its range is one run with one plan per amplitude, from the reference
value out to each end. The S verdict is about a set of runs, so it lands like one, with
an id of its own naming the sweeps it rests on.

Three things it does that are easy to get wrong.

- **An input is swept with the components that read it**, not with the base body alone.
  The input layer declares every input whether or not anything reads it, so sweeping a
  disease or appetite input over the base body shows nothing moving — which reads as a
  dead input when it is really an absent component. The set is found by asking the
  library which inputs a set is active in, not from a hand-kept table.
- **The dead-readout criterion refuses a partial sweep.** It counts how many of the
  inputs move a readout past its bound, so on two sweeps every readout looks dead. Run
  fewer than all the cards and it says it cannot judge, rather than reporting dozens.
- **Coupling stated in prose is not applied, and says so.** Four cards require two
  inputs moved together and describe how in a sentence. The sweep moves one input, and
  the verdict marks those cards, because a cell whose mechanism needs the coupling has
  not been judged by that run.

## What is not here yet

- The page. The order of work (ADR 0187) is the core and the command line first.
- The D group: staged courses, the two-stage protocol for chronic illness of ADR 0186
  point 11, and withdrawal.
- Of the S criteria: the step-size comparison (1 day against 7), the energy-neutral
  compensation for the exercise inputs, the extreme-robustness run an order of
  magnitude outside the bounds, and the audit of saturation points across equations.
  These need a second run or a reading of the components, not a second judge.
- Copying a verdict out into the project's internal home works through
  `VH_VERDICT_PATH`; with no such path set, the run directory keeps the only copy.
