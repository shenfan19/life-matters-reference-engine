# 0187 — The Virtual Human Tool: Presets, Runs and Verdicts

**Date**: 2026-12-26
**Status**: ✅ implemented — the core, the command line, the page, and the P, S and D group judges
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

**12. A phase of a disease card is passed by reaching its interval or by ending inside
it, and which one is the phase's own definition.** The expectation file dates onset at
the first crossing of the diagnostic threshold and peak at the worst point of the
untreated course, so both are reached: any day of the window inside the interval is
enough, and asking a peak to hold for its whole window would fail a body for
recovering. Resolution is the outcome of the natural course and chronic is a steady
state, so both are held: the value at the end of the window is what is judged.
Reaching, used everywhere, passes a readout for crossing an interval on its way past.

**13. A phase the card dates by a state rather than by a day is one day, not a
stretch.** A stage of chronic kidney disease is where the filtration rate is, a
subclinical thyroid is where the severity input is. The defining readout is the first
one of the phase that has an absolute interval **and that the components actually
have**; the day is the first day inside the interval for onset, the day of largest
departure from the empty arm for peak, and the last for a held phase. Taking the whole
stretch instead passes a card for passing through: the thyroid peak holds its defining
interval for 1821 days, over which the body gains 26 kg, and so goes through the 2 to
5 kg the card asks of water retention. Taking a defining readout the body does not
have — the thyroid card opens with thyrotropin — leaves the phase unjudged and reports
it as never happening, which says nothing about the body.

**14. Taking a perturbation away is written down, not left to the end of a segment.**
A plan segment that runs out does not put its input back: the engine holds the last
level it was given. Every dose arm therefore ends with a segment that sets the input
to the body's own reference value. Without it a five-day exposure ran for the whole
course and the acute infection card was judged for not clearing an infection it was
still being given.

**15. A disease verdict reports time to peak, half-life and recovery time, and counts
none of them.** A readout can be the right size at the wrong time, and an interval
judged inside a phase window cannot see that; where a failing cell does reach its
interval on a later day, the verdict says that the size is right and the timing is
not. The acute infection card asks for the peak time and half-life of C-reactive
protein outright. Recovery time needs a band that no card states, so the band is the
report's own and is labelled as such wherever it appears; a readout the illness never
moved is reported as never having left, not as having recovered at once.

**16. The two tiers of the D group are summed apart.** Six of the nine cards carry
`counts_toward_pass: false`, standing for a hole in the treatment side — no drug input
exists for them — and the expectation file says to record them separately. One total
over all nine would either fail the requirement for a hole already known, or hide the
hole; the requirement reads the counted tier and the verdict prints both.

**17. A chronic card's protocol is data: a ramp, or a target solved for.** The risk
factors of the chronic cards rise over years, so an input carries `ramp: true` and
walks from the body's own reference value to its dose over the input's own `days`; the
start is not written down because it is the reference value, which the engine gives.
Where a card states where the body should end up rather than what to feed it, the input
carries a `target` — a readout, a value, the day to reach it by, and whether to hold it
afterwards — and the level is found by solving, not by a number in the file. That keeps
to ADR 0186 point 4: the expectation is data, the judge is code. A stepped arm of each
input is run beside the course, which is what the cards mean by "the step version is
still to be run, as a time-constant check".

**18. Two stages, bisection then secant, each with a stated stopping rule.** The first
stage brackets the level on both sides of the reference value and bisects to a tenth of
a percent of the target. Going up only assumes the target is above where the body
already is, and on the hypertension card it is not: the other risk factors ramping by
themselves carry the body past the weight the card asks for. The second stage, for a
target to be held, is a secant iteration on the maintenance level, stopping when the
body is energy neutral by ADR 0186 point 8 — under 5 kcal a day — with the mass drift
reported beside it. Subtracting the balance from the intake is only the first step: a
lighter body spends less, so the balance moves by about a fourteenth of what the intake
does, and over a thirty-year hold that left the iteration crawling. A maintenance level
that did not converge is reported as such, because a phase read off a body that drifted
ten kilograms is reading the input as well as the illness.

**19. A phase dated by a state names the readout that dates it.** `dated_by` on the
phase says which one. The fallback — the first expectation with an interval that the
body has — once dated the G3b stage of chronic kidney disease by uric acid, because the
filtration rate had not got there, and uric acid dates no stage of anything.

**20. A phase the body never reaches is a failure of the body, not a gap.** Counting
only the cells passed the kidney card on the two cells of the one phase that happened.
A phase the expectation file dates by nothing at all stays a gap, because that is a hole
in the expectations; a phase it dates by a state the body never enters is the body's.

**21. An input with neither a dose nor a target does not stop the card.** The pneumonia
card stacks on cigarettes and names no amount. The card is run without it and the
verdict says which half of the protocol was not applied — the same answer as for a
coupling stated in prose, and for the same reason: refusing the card throws away what
the rest of the protocol shows, and running it silently attributes to the illness what
was never raised.

**22. One question, one place: `status`.** "Does the virtual human pass right now" is
answered by one call that reads the latest verdict of each group, and it lives in the
core because both shells ask it — a copy in the page would be a second answer. The
answer carries two qualifications without which it would be worse than none. Whether
the three verdicts were made against the same body: they come from three commands and
three artifacts, so a P verdict from before a component changed and an S verdict from
after it are each true and must not be added up, and the manifests carry the commits so
this is checked rather than assumed. And whether any of them is a partial run: a verdict
over two of the S group's twenty-nine inputs is a debugging run, and the first time
`status` ran it was reporting exactly that as R2 PASS.

**22a. A verdict carries the commits itself, not only its run manifest.** Point 22 was
implemented over the manifest, which is right for `status` and wrong for everything
else: the verdict is the file that gets copied into the project's home and read on
another machine, where the manifest is not. Only the P verdict carried the commits; the
S and D verdicts named none in their json and had no such line in their reports, so the
copy in the home could not say what it was a verdict about, while `status` looked
correct throughout because it reads the manifest. One stamp now writes the engine
commit, the library commit, the core version and the verdict's own id into all three.
Where there is no checkout to read a commit from, none is claimed, rather than writing
null into the field that names the body.

A verdict records the version that ran it, and is not brought forward to match the
code afterwards. The three verdicts of 26 December say `vh_core 0.5.0` while the core
says 0.5.1, because 0.5.1 is the stamp itself and changes no number a verdict contains.
Rerunning to refresh the label would produce the same numbers under a new name, and on
that logic every version bump would owe eighty seconds of simulation. What the label
is for is saying which version produced these numbers, not which version was current
when they were last looked at. `status` is unaffected: it reads the engine and library
commits, and the core version takes no part in whether the three may be read together.

**23. The page reads artifacts and runs nothing of its own.** It shows the three
requirements, the detail of whichever group is picked — the resting panel with its
expected interval and its distance from it, the sensitivity cards with the readouts
that fail, the disease cards with their phases, cells and recovery times — the
artifacts on the machine, and a curve of any readout of any course, one line per arm.
Its buttons call the same endpoints the command line calls, and then it re-reads what
they landed. So there is nothing on the page that a person cannot get from a command,
and nothing an agent reads that the page does not show.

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
