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

## Illness, and the D group

    python plugins/virtual_human/backend.py disease              # every card, about 30 s
    python plugins/virtual_human/backend.py disease D01 D03      # a few cards
    python plugins/virtual_human/backend.py disease --sex female

A D card is a course, not a reading. `disease` brings the body to the state the card
describes and watches it through the phases the card names:

- One run per card. Inside it, one arm per dose — a card gives a dose per clinical
  severity — plus an empty arm, plus, where the card names several inputs that go
  together, one arm that applies them at once. The dehydration card wants unsafe water
  and too little of it at the same time, and either alone is not the card.
- A dose is the value the input is held at, not an increment, and every arm ends with
  a segment putting the input back at the body's reference value. A segment that
  merely runs out leaves the engine holding the last level it was given, which once
  meant a five-day exposure ran for the whole course.
- A phase dated by a day is that stretch of the main arm. A phase the card dates by a
  state — a stage of kidney disease is where the filtration rate is — is one day of
  it: the first day inside the defining interval for onset, the day of largest
  departure from the empty arm for peak, the last day for a held phase.
- Onset and peak are passed by reaching their interval, resolution and chronic by
  ending inside it. That is how the expectation file defines the four phases.
- `baseline_delta` and `rel_change` are measured against the empty arm on the same
  day, which subtracts the drift of an ageing body with it, and against the moment of
  withdrawal once the perturbation is taken away.
- A failing cell that does reach its interval on a later day says so, because the size
  being right and the timing being wrong calls for a different fix than the size being
  wrong.
- Time to peak, half-life and recovery time are reported and count toward nothing. The
  recovery band is the report's own reading, not any card's, and is labelled so.
- The cards that carry `counts_toward_pass: false` are summed apart from the rest. They
  stand for a hole in the treatment side, not for a failure of the body.

### The two-stage protocol

Four cards are chronic, and a chronic course cannot be a dose. Their protocol is data,
in two pieces:

- `ramp: true` on an input: it walks from the body's own reference value to its dose
  over its own `days`. The cards insist on this — their phase dates are the natural
  history of risk factors accumulating, and under a step input the blood pressure of
  the hypertension card finishes in two months, so a date judged against it measures
  the readout's fourteen-day time constant and not the disease. The start is not in the
  file: it is the reference value, which the engine gives. A stepped arm of each input
  is still run beside the course, which is the time-constant check the cards ask for.
- `target` on an input — a readout, a value, the day to reach it by, and whether to
  hold it — in place of a dose. The level is solved for: bracketed on both sides of the
  reference value, then bisected to a tenth of a percent. Both sides, because the other
  risk factors of the hypertension card carry the body past the 91.3 kg it asks for all
  by themselves, so reaching that target needs *less* intake than the reference.
- For a target to be held, a second stage finds the maintenance level by a secant
  iteration, stopping when the body is energy neutral by the 5 kcal a day of ADR 0186
  point 8. Subtracting the balance from the intake is only the first step: a lighter
  body spends less, so the balance moves by about a fourteenth of what the intake does.
  The mass drift is reported beside the balance, and a level that did not converge is
  said to be one — a phase read off a body that drifted ten kilograms is reading the
  input as well as the illness.

A phase dated by a state names the readout that dates it, `dated_by`. Without it the
judge takes the first expectation with an interval, which once dated the G3b stage of
chronic kidney disease by uric acid because the filtration rate had not got there.

A phase the body never reaches fails the card. Counting only the cells let the kidney
card pass on the two cells of the one phase that did happen.

The verdict lands as `d_group_<sex>_<date>_<hash>/`, naming the courses it rests on.

## The page, and one question in one place

    python plugins/virtual_human/backend.py status          # the same answer, as text

`status` answers "does the virtual human pass right now" by reading the latest verdict
of each group, and says two things the answer is worthless without:

- **Whether the three verdicts are about the same body.** They come from three commands
  and three artifacts, so a P verdict from before a component changed and an S verdict
  from after it are each true of the body they were run against and must not be added
  up. The manifests carry the engine and library commits so this is checked rather than
  assumed; when they differ the answer says so and names them.
- **Whether any of them is a partial run.** A verdict over two of the S group's
  twenty-nine inputs is a debugging run. The first time `status` ran, that is exactly
  what it was reporting as R2 passing.

It lives in `vh_core`, not in the shells, because both shells ask it.

The page is `dist/index.html`, hand-written, no build step and nothing loaded from the
internet. Across the top are the three requirements, each a button into its detail:

- **R1** the resting panel, every check with its expected interval, what the body reads,
  how far outside it is, and whether the interval was carried over from the other sex.
- **R2** the sensitivity cards, each with the readouts that fail, the span seen against
  the bound, and the dead-readout summary.
- **R3** the disease cards, each with its phases and how each was dated, its cells, the
  halves of a protocol that were not applied, and the recovery times.

Below that are the artifacts on the machine and a curve of any readout of any course,
one line per arm. The buttons call the same endpoints the command line calls and then
re-read what those landed, so the page runs nothing of its own: what it shows is what
an agent reading the same run directory sees.

## What is not here yet

- Treatment, on every card: no drug input exists in the components, so the whole
  treatment side of all nine cards is unjudged. That is the hole the six `recorded`
  cards stand for, and it is the components' to fill, not the plugin's.
- Of the S criteria: the step-size comparison (1 day against 7), the energy-neutral
  compensation for the exercise inputs, the extreme-robustness run an order of
  magnitude outside the bounds, and the audit of saturation points across equations.
  These need a second run or a reading of the components, not a second judge.
- Copying a verdict out into the project's internal home works through
  `VH_VERDICT_PATH`; with no such path set, the run directory keeps the only copy.
