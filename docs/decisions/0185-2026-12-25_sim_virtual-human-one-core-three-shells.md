# 0185 — The Virtual Human in the Engine: One Core, Three Shells, and Indicators as Pack Acceptance

**Date**: 2026-12-25
**Status**: 📋 decided, implementation pending

---

## Background

The virtual human of the model library is fifteen body system components sharing one variable namespace, plus an input layer and an optional appetite component. It is the load-bearing piece of the project: papers cite it, and the games Care for You and Wings ask it for a body. What it has is structure and composability; what it lacks is accuracy, and the coefficients are mostly empirical values whose direction comes from the literature and whose magnitude is uncalibrated.

Three things made this hard to work on from the engine side.

- The `one_life` plugin of ADR 0164 was the only virtual-human page the engine ever had, and it was withdrawn on 2026-12-04 and removed. Since then nothing in the engine knows what a virtual human is, and every experiment on it is a hand-written script that imports the stability ladder of the model library.
- The CLI, `cli/main.py`, runs one model's simulation and optimization and knows nothing about plugins; a plugin backend runs the engine in-process through `PluginContext`. Which of the two a virtual-human tool should sit on had never been written down, so each new script picked one.
- The same facts about where the pieces live are stated in four places: this repository's ADRs, the model library's reports, the project's internal screening file, and the project plan. Finding them again costs more than using them.

The separation this aims at is the one a structural solver has: a deck of data, a solver that advances it, pre- and post-processors that never contain physics, and one result format that leaves the program. The pieces for that already exist here — the model library, `ReferenceEngine` with the pluggable solvers of ADR 0163, bundle plugins of ADR 0157, and packs as the one way out of ADR 0166 — but no decision ties them to the virtual human.

## Decision

**1. The body is only ever in the model library.** No plugin, page, script or test carries a physiological equation or coefficient of its own. A page that names a quantity names the variable of a component behind it. This is the rule ADR 0164 arrived at for the mortality terms, where the plugin read the expressions out of the loaded model instead of copying them, and it is kept as the general rule: a copied coefficient drifts from the model the first time the model changes.

**2. One core, three shells.** A package `vh_core` holds everything that knows what a virtual human is: assembling a body from components, running it over an input schedule, reading out the quantities, and judging a result against the indicator expectations. It is plain Python, with no HTTP and no page. Three shells sit on it as siblings, none of them a wrapper of another:

- the plugin's endpoints, which the GUI calls, for looking at a body;
- `backend.py` run as `__main__`, a command line for agents, scripts and CI, as `plugins/game_bridge/backend.py` already does with `pack` and `install`;
- the regression tests, which call the core directly.

The core runs the engine in-process, through `PluginContext.fetch_model` and a private `ReferenceEngine`, the way ADR 0164 replayed a life. It does not shell out to `cli/main.py`. A second CLI wrapped around the first would pay a temporary YAML, a process and a CSV parse for every evaluation, and a sweep of every input over several magnitudes makes thousands of them.

`models/test_validation/human_body_realism/vh_lib.py` is this core in embryo — `make_runner`, `run`, `ref`, `STATES` are already its interface. It is promoted into `vh_core` and the model library's anchor tests import it from there, rather than the engine-side tool living under the library's test folder and importing the stability ladder to start up.

**3. A body is picked by a preset, not assembled by clicking.** A preset file names which components are included, which reference individual is used (sex, age, initial values) and the template of the input schedule. People differ only by initial values, seed and the environment they are in, which is the rule the project plan already states for the games, and the shape the system files of the game bridge already have. A family of three to eight people in Care for You is one preset with that many sets of initial values, not that many files.

**4. The page shows a checkup sheet, curves and a paired comparison.** The checkup sheet is the P group of resting readouts, each with its reference band, so a reader sees at once which ones are outside it. The curves are any readout, grouped by system. The comparison puts two bodies or two input schedules side by side and draws the difference, not two absolute curves, because the discipline of the virtual human is that every change is a deviation from the reference state.

**5. The indicators are the acceptance scenarios of the pack.** A pack is the one way LM leaves the engine (ADR 0166), and a sim pack is written only after it agrees with the engine within a relative 1e-6. ADR 0166 left a place for a system's acceptance scenarios and noted that no system names any, so the check is always skipped. The virtual human system is the first to fill it: the P, S and D indicator groups — resting physiology, the sensitivity and robustness matrix, and the disease and treatment panel — are named as its acceptance scenarios, so they run when a pack is built and a pack that fails them is not written. Downstream verification and comparison then live on the way out, instead of in a second set of scripts beside it.

**6. Expectations are data in the model library, judging is code in the plugin.** The expected ranges, the clinically distinguishable thresholds and the sources of each indicator are YAML in the model library, beside `anchors_spec.yaml`, which is already of this kind. The code that runs a body and compares it with them is in `vh_core`. Neither side holds both.

## Alternatives considered

- **A virtual-human CLI that calls the sim CLI.** It keeps the engine untouched, and every evaluation costs a temporary file, a process and a CSV parse, with the result reachable only as text. The sweeps this is built for make thousands of evaluations.
- **Put the core in the model library instead of the plugin.** The library's anchor tests would import nothing new. But assembling, reading out and judging are engine-side tools, and the library would then hold code that imports the engine, which is the arrangement that already makes `vh_lib.py` awkward to run.
- **Keep the physiology in the plugin and treat the library as reference data.** A page would answer faster and could be written without the library. The coefficients would be duplicated, and ADR 0164 found that naming a quantity from a copied formula drifts from the model at the first change.
- **Hold a running body between calls.** A session would make a sweep cheaper. The plugin framework gives a plugin no session of its own, the host cleans sessions on a timer, and a comparison with a changed input needs a second body anyway. Replaying from a record was chosen for the same reason in ADR 0164.
- **A separate verification tool downstream of the pack.** It would not block a bad pack from being written, and it would be a second place where the expectations live.

## Scope of impact

- New: `plugins/virtual_human/` with `manifest.yaml`, `backend.py` (endpoints and `__main__`), the package `vh_core/`, `dist/` and `docs/`; a preset format and the first presets; the virtual human system file naming its acceptance scenarios; tests under `test_verification/`.
- Changed: `plugins/README_bundle_plugins.md` and `docs/cli.md` gain the statement that a plugin's command line is its own `backend.py` and not a layer over `cli/main.py`; `CHANGELOG.md`.
- From the model library: the indicator expectation files beside `anchors_spec.yaml`; `human_body_realism/vh_lib.py` becomes a thin import of `vh_core`.
- Not changed: the engine core, the solvers, the plugin framework, the GUI, the pack format and the game bridge.

## Open items

- Which indicators of the P, S and D groups are cheap enough to run on every pack build, and which stay a separate run, is not settled; the sensitivity matrix sweeps every input and is the expensive one.
- The treatment input hooks the disease panel needs do not exist in the components yet, so the treatment side of the D group cannot be an acceptance scenario until they do.
- Whether the preset format is a new kind of file or a use of the existing system file of the game bridge is left to the implementation.
