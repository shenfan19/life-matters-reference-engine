# Changelog

This file records engineering changes to the LM Reference Engine repository (`cli/`, `reference_engine/`, `gui/`), grouped by subsystem and ordered chronologically within each group. Each entry tries to state what changed in one sentence; the full decision background is in the corresponding numbered ADR under `docs/decisions/`.

The YAML model library is outside this file's coverage; it is maintained independently in [life-matters-models](https://github.com/shenfan19/life-matters-models), and each model's own change history is recorded in that file's `metadata.log` field.

## [Unreleased]

### Backend

- Extra model libraries (ADR 0183): `LM_MODELS_EXTRA` mounts `name=path` entries beside the primary library as top-level folders of the model tree. The loader, the GUI file endpoints, the optimizer export, the scenario converter and the CLI resolve `<name>/...` paths into them. A rooted import in an extra library looks in its own library and then in the primary one, and a file of the primary library cannot import from an extra one. `paths.py` reads the untracked `.env.local` before `.env`, and the CLI reads the primary library from `paths.py` like the GUI backend.
- LM format 1.1 (ADR 0178): equations read `year`, the calendar year of the step, and `lonlat`, the place of the run from a `lonlat` variable or `simulation.lonlat`; `in_box` and `near` judge the place; variables may hold arrays of numbers; an equation may take its values from a table, `rows` with `key`, `fill` and `data`, inline or from a CSV file under `models_csv/`; an import that starts with `/` names a file from the root of the model library, also from a file outside it. A model that uses these runs on the reference solver.
- A step records in `fired_equations` the equations whose condition held, in the order they ran (ADR 0180).
- A row of a table equation may carry `evidence_level` beside `reference` and `note`; it is text, not a variable (ADR 0181).

### Plugins: game bridge

- Game bridge 0.1.1: the sibling game folders it reads and writes are renamed `game-care-family`, `game-past-come` and `game-past-live`, also the default folders of `CARE_PATH` and `PAST_PATH` in the tests.
- Two of the sibling game folders are renamed again, to `game-past-arrive`, the game The Past Is Yet to Arrive, and `game-past-be`; the bridge, its texts and its tests follow.

### Plugins: History

- New plugin `plugins/history` (ADR 0180): the tools of the world grid, moved from `data_past/tools` of the model library, now read the layers of `models/history` through the loader of the engine and evaluate them with one step of the engine, in place of an evaluator of their own. Exported cells give the same values as before. `export_point.py` writes a cell as a point of LM format 1.1, the changes of its years in tables of equations; `collect_anchors.py` is removed, the anchors being written by hand beside the grid (ADR 0181).

### Plugins: virtual human

- Virtual human 0.5.1: a verdict now says which body it was made against. The run manifest has always carried the engine and library commits, but the verdict is the file that gets copied into the project's home and read elsewhere, and only the P verdict carried them: the S and D verdicts named no commit in their json and had no such line in their markdown at all. `status` looked right throughout because it reads the manifest, not the verdict. One `_stamp` now writes the commits and the verdict's own id into all three, and the S and D reports open with the line, so a verdict that has been copied away from its run can still say what it is a verdict about (ADR 0187 point 22). Outside a checkout no commit is claimed rather than `null` being written where one belongs.
- Virtual human 0.5.0: the page, and `status` (ADR 0187 points 22 and 23). `status` answers "does the virtual human pass right now" from one place, reading the latest verdict of each group, and says two things the answer is worthless without: whether the three verdicts were made against the same engine and library commits, since each is true only of the body it was run against, and whether any of them covers only part of its group — the first run of it was reporting a two-of-twenty-nine debugging sweep as R2 passing. It lives in `vh_core` because both shells ask it. The page, a single hand-written `dist/index.html` with no external resources, shows the three requirements across the top, the detail of whichever group is picked — the resting panel with its expected interval and distance from it, the sensitivity cards with their failing readouts, the disease cards with phases, cells and recovery times — the artifacts on the machine, and a curve of any readout of any course, one line per arm. Its buttons call the same endpoints the command line calls and then re-read what those landed, so the page runs nothing of its own and shows nothing an agent reading the same run directory cannot see. The verdict artifacts of the S and D groups now hash the identity they store, which they did not: `run_id` was taken over the identity plus a preset name that was then left out of the manifest, so the id could not be recomputed from the artifact it named.
- Virtual human 0.4.0: the two-stage protocol, so the four chronic cards of the D group run (ADR 0187 points 17 to 21). A card's protocol becomes data: an input may carry `ramp: true`, walking from the body's own reference value to its dose over its own `days`, which the chronic cards insist on because their phase dates are the natural history of risk factors accumulating and a step input measures nothing but the readout's time constant; or a `target` — a readout, a value, a day to reach it by, and whether to hold it — in which case the level is solved for rather than written in the file. The solver brackets on both sides of the reference value and bisects to a tenth of a percent, then, for a target to be held, runs a secant iteration on the maintenance level until the body is energy neutral under the 5 kcal a day of ADR 0186 point 8, reporting the mass drift beside it and saying plainly when it did not converge. A phase dated by a state now names the readout that dates it, `dated_by`, instead of falling back to the first expectation with an interval, which had dated a stage of chronic kidney disease by uric acid. A phase the body never reaches fails the card rather than leaving it to pass on the phases that did happen. An input with neither a dose nor a target no longer stops its card: the card runs without it and the verdict names the half of the protocol that was not applied.
- Virtual human 0.3.0: the D group judge, illness. An eighth command and endpoint, `disease`, brings the body to each disease state of the expectation cards and judges the course phase by phase: one run per card, one arm per dose, an empty arm beside them, and — where a card names several inputs that go together — one arm applying them at once. A phase dated by a day is that stretch of the main arm; a phase the card dates by a state is one day of it, the first day inside the defining interval for onset, the day of largest departure for peak, the last for a held phase. Onset and peak are passed by reaching their interval, resolution and chronic by ending inside it, which is each phase's own definition in the expectation file. `baseline_delta` and `rel_change` are measured against the empty arm on the same day, so the drift of an ageing body is subtracted with it, and against the moment of withdrawal once the perturbation is taken away. A dose arm ends with a segment that puts its input back at the body's reference value, because a segment that runs out leaves the engine holding the last level. A failing cell that reaches its interval on a later day says so: the size is right and the timing is not. Time to peak, half-life and recovery time are reported and counted toward nothing. The four cards whose protocol is `two_stage`, whose target the cards state only in prose, are reported as not run rather than approximated. The counted and recorded tiers are summed apart, as the cards ask. The verdict lands as `d_group_<sex>_<date>_<hash>/` beside the courses it names (ADR 0187 points 12 to 16).
- Virtual human 0.2.0: the S group judge, sensitivity. A seventh command and endpoint, `sweep`, runs every input of the sensitivity matrix at a ladder of amplitudes around its reference value — one run per input, one plan per amplitude, the reference value always among them — and judges each card against the library's `vh_expect_s.yaml`: that the input moves at all, the direction and monotonicity of each readout it names, the floor each readout must clear, reversals between segments of the ladder, and readouts no input can move. An input is swept with the components that actually consume it, asked of the engine rather than read from a hand-written list, because an input declared by the input layer may be read only by an optional component and would otherwise look dead. The dead-readout criterion counts how many inputs move a readout, so it refuses a partial sweep and says it cannot judge rather than reporting every readout as dead. Where a card asks two inputs to move together and says how only in prose, the sweep moves one and the verdict says so, so an attribution from such a card is not taken as settled. The verdict itself lands as `s_group_<sex>_<date>_<hash>/` beside the runs, naming the sweeps it rests on.
- New plugin `virtual_human` 0.1.0 (ADR 0187), the core and its command line; the page comes later. `vh_core` assembles a body from the components of the library, advances it over an input schedule, and judges the result against the library's expectations. Every simulation lands as a run before anything looks at it: `output/vh_runs/<run_id>/` holds the scenario it was made from, `manifest.json` in two halves — the identity that decides the numbers, including the engine and library commits and the sha256 of every component file, and the provenance that does not — plus `readouts.csv` by plan, `panel.json` and, once judged, `verdict.json` and `verdict.md`. `run_id` is the hash of the identity half, so an unchanged rerun keeps its id and is not run again, and two runs are comparable exactly when their ids or manifests say so. Six commands are six endpoints of the same names and arguments: `presets`, `run`, `runs`, `read`, `judge`, `diff`; `diff` reports what moved and what newly passes or fails. A body is picked by a preset, a small YAML naming the components, the reference individual and the input template; the initial values and the maintenance intake of an individual stay the library's data. The P group judge is implemented, with the baseline run a relative criterion is measured against, the carry-over rule of ADR 0187 point 10, and the window language of point 11; the S and D groups and the page are not.
- The place of the virtual human in the engine is decided (ADR 0185), not yet implemented: one core and three shells. A `vh_core` module under `plugins/virtual_human/` holds the acceptance runs; the plugin endpoints, `backend.py __main__` and the tests are three shells over that one core. The core reaches the body in the same process through `PluginContext.fetch_model` and a private `ReferenceEngine`, and never calls `cli/main.py` as a subprocess, so the virtual human is no second shell over the Sim CLI. A preset names the body; the page is a panel of readouts, curves and a difference column against the expected intervals. No physiological formula enters the plugin, the page or the tests: the body lives only in the model library. The P, S and D metrics become the acceptance scenarios of the virtual human pack, which ADR 0166 left a place for.

### Plugins: LM Pack

- `facts` in `lm/deploy.yaml` (ADR 0180): `deploy` writes the points of `models/history/points` and the cells of the world grid a game names into the facts pack `lm/packs/facts`, each an LM point model, checked by loading it in the engine. A point carries its anchors and calibration target from the calibration of the grid (ADR 0181). The facts pack is no slot of `slots.json`. The Sim runtime is copied only when a slot holds a sim pack.
- LM Pack 0.3.0: the bundle page downloads Model, generic Sim runtime and model-matched Opt archives; API failures now reach the status area. Model and Opt exports deploy into isolated temporary trees and tolerate a previously cached `deploy` function without the `store_dir` parameter.
- New plugin `lm_pack` (ADR 0179). It makes the packs a game runs from LM files of the library as they are. A sim pack is a system file with its imports merged by the loader of the engine. Its inputs are the variables of type `input`, delivered as their regimens say, and its outputs are `simulation.output_variables`. The person files of the game are compiled into `people.json` as the values they change and their seed. An opt pack is the optimization block of an LM file as a rollout decider, with the same objectives and constraints the optimizer of the engine searches.
- `lm_pack.py deploy <game>/lm` reads `deploy.yaml` of the game. It makes every pack, checks it against the engine within a relative 1e-6 for the system and for each person, and checks that the decider decides without changing the body. It then installs the packs into `packs/`, writes `slots.json` and copies the runtimes lm-sim and lm-opt 0.2.0 with their stamps. `build` and `check` make a pack alone and verify the runtime copies of a game. The same functions are endpoints of the plugin.
- The checks run the first plan of the file, the one the engine runs, so a file can keep an example day first for runs and a plan `default` that only declares how a game writes its inputs. Presets such as an age group or the severity of a condition are compiled into `people.json` like person files.
- Sim contract 2 and opt contract 2: a game writes inputs as `{var, value, source}` and reads outputs by variable name. Deliveries come from the pack, a snapshot restores across packs of one signature, and candidates of a decider are lists of writes.

## [2.1.0] - 2026-12-09

Version 2 reworks the interface of the engine. The work is organised in projects, several open at once as tabs in split panes, each with its own model, settings, results and pages. Several models are selected together and run and optimized as one composition, a scenario file that imports them and is not written, with the simulation settings, the plans and the optimization taken from the member the user chooses. The versions 2.0.1 to 2.0.3 were not released on their own; their changes are part of this release.

### GUI: projects and pages

- Projects as tabs (ADR 0169). A project is one tab with its own selected model, run settings, the sessions of every model it opened with their plans and optimization results, and the curves of its last run, kept in the browser under `lm_p:<id>:sim_persist` and `lm_p:<id>:model_sessions`. The same model in two projects has two sessions. The first load moves the 1.x keys `sim_persist` and `lm_model_sessions` into a first project.
- Tabs sit in panes. A tab is dragged to reorder it, onto another pane to move it there, or onto an edge of a pane to split that pane; the line between two panes resizes them. The layout is kept under `lm_workbench`. Every project stays mounted, so switching or moving a tab does not stop its run.
- The tab menu renames, duplicates, saves to a `.lmproject.json` file, splits right or down, and closes a project; the tab bar creates a project and opens a project file. The project in the pane in front writes the address bar and the status bar.
- Every view and every bundle plugin is a page of the project, called a plugin in the interface (ADR 0170, 0173). A new project has two pages on its rail, Models and Overview. The plus at the foot of the rail opens the plugin library, which lists the pages by group with a line on what each does and adds one to the rail; a right-click on a button removes it, and the last one stays. A page that a link or another plugin opens is added by itself, and the menu of the empty rail restores the default pages. The 1.x keys `lm_rail_order` and `lm_rail_hidden` are no longer read.
- A project shows one page until the user opens a second (ADR 0173). It opens on the model library when it has no model and on the overview when it has one. A second page opens beside the main one from the right-click menu of a rail button, on the left or the right; its bar swaps the two pages, moves it to the other side or closes it, and the line between them shares the width. The main page and the page beside are kept with the project.
- A compact display style (ADR 0171), chosen in the settings beside Standard, which stays the default: the same font, 24 px controls, 20 px tree rows and a view rail of icons, with its own font size starting at 14 px.

### GUI: the model library and the model picker

- The model library is a page, Models, instead of a fixed panel at the left of the project (ADR 0172). A plain click on a model while the library is the main page opens the model on its overview.
- A star on a model marks a favorite. The favorites are listed at the top of the library and in the model picker of every project, kept for the browser under `lm_favorite_models`.
- The model toolbar starts with a model picker: the favorites, the models and compositions the project opened, and a search of every model by title or path (ADR 0175). A composition opens again with its members in order and the sources it was last used with. A selection made one model at a time is one entry until a setting is edited, a run started or a source chosen on it; an entry the history had before is kept. Each entry has a cross that takes it out.

### GUI: several models run as one

- Models selected together run and optimize as one (ADR 0174). In the model library Ctrl or Cmd with a click adds a model to the selection or takes it out, Shift with a click adds a range, and a switch in the header shows a checkbox on every model. Two models or more open as a composition, a scenario file that imports them in order and is not written; its outputs are those of every member.
- A composition bar under the model toolbar shows the members, dragged into another order or taken out, the button that saves the composition as a scenario file, or downloads it on the online demo, and the member the simulation settings, the plans and the optimization each come from, or none. It flags the variables updated by several files, and the variables declared with different types, which stop the run. A composition opens from a link `/composition/<tab>?m=...&m=...`, with its sources.
- One selection per project: the library, the pages and a plugin that takes several models share it. The settings edited by hand go with the selection to a new composition, after the entries that refer to a variable it lacks are listed and removed.
- With two models or more selected, the library shows a Compose button that opens them in the model editor, where the composition bar saves them as a scenario file. Copying the content of several files into one is gone: the merge button of the model editor is removed, and import is how models are put together.

### GUI: the model editor

- The model editor is a page like the others and shows the models selected (ADR 0175): a card for a model, a card for each member of a composition, under the model toolbar. Its own ticks in the library, the library kept beside it and the lock of the other pages are gone. New file, upload and split are on the right of its toolbar; a model created or uploaded becomes the selection. A file saved is read again for every page; a file deleted leaves the selection.

### GUI: other changes

- On the online demo one browser window runs at most two jobs at once across its projects, of which one optimization (ADR 0177). The run button of a project that would go past the limit is off, and its tip names the runs that hold it. The limits come from the server.
- The start and end date fields hold a whole date at every font size.
- Canvas charts, the simulation chart, the optimization progress chart, the Pareto chart and the Pareto regrouping chart, draw again when their size changes, so they are right after a window or pane resize and when a background tab is shown.
- The version in the status bar and the About dialog is read from `gui/package.json` at build time, so a release sets it in one place. The 1.3.0 build had shown v1.2.0.
- The About dialog no longer has a section on downstream applications.
- `npx vitest run` skips `temp_*` folders.

### Backend

- `POST /api/composition` builds and resolves a composition of library models with its sources and conflicts. `POST /api/simulation/start` and `POST /api/optimizer/run_yaml` take a model as data in `model`, loaded with its imports by `LoaderEngine.fetch_data`.
- `POST /api/merge` is removed.
- The validator rejects an equation that writes an `input` or a `parameter` (ADR 0176): an equation writes only states, regimens set inputs, and `value` sets parameters once at load. The error names the equation, the variable and its type.
- `GET /api/config` gives `browser_jobs`, the runs one browser window may have going at once on the online demo and how many of them may be optimizations, from `LM_MAX_JOBS_PER_BROWSER`, default 2, and `LM_MAX_OPTS_PER_BROWSER`, default 1 (ADR 0177). The global caps `LM_MAX_CONCURRENT_SIMS` and `LM_MAX_CONCURRENT_OPTS` are unchanged.

### Plugin system

- A bundle plugin names the group it is listed under in `ui.group`: `model`, `analysis`, `export` or a name of its own; without it the plugin is listed under Other. VE Graph, Body Map and Compose are in `model`, Uncertainty and Robust Pareto in `analysis`, Export in `export`.
- Compose shows how the models selected together are joined; its merge button and the endpoints `suggest_output` and `check_output` are removed.
- The game bridge export target `tp` is renamed `past`, after the game The Past Is Yet to Come: `export past`, `to_past`, the output files `<system>.past_fragment.yaml` and `<system>.past_bridge.json`, the test variable `PAST_PATH` and its default folder `game-past-yet-come`. The old name is not kept.
- The `traveler_stay` system of the game bridge takes `food_intake` from the game. The bridge file of `lifestyle_inputs` maps it to `energy_intake`, food energy in kcal per day, so a shortage of food reaches the gut and the energy balance of the body. The conformance fixture `traveler_stay_days` writes daily food as a total.

## [1.4.0] - 2026-12-05

### GUI

- Saved interface state can no longer keep the GUI from opening. Every reader of the browser's saved state checks its shape: a model session the simulation cannot restore is dropped and the model starts from its file, fields of the wrong type fall back to their defaults, and a finished optimization no longer writes a session that holds only its result. A load that does not settle within three seconds is noticed by the next one, which sets the interface state aside and starts clean, with a notice to bring it back; an error while drawing shows a screen that offers the same reset instead of a blank page. Language and font size are never set aside. The keys and the rules are in `gui/src/core/savedState.ts`.
- The saved model sessions are read once per page instead of on every render.
- Visits to the online demo are counted by the shared anonymous counting service at pulse.lifematters.dev. No identifier is sent.

### Backend

- Removed the backend visit counter: the `/api/visit` and `/api/stats/<token>` endpoints, `routes/visits.py`, the `LM_STATS_TOKEN` setting and its generation in `scripts/scs_setup.sh`.
- The About dialog shows Life Matters（大德曰生） in all supported languages. The workbench title and citation metadata continue to use the existing English project name.

### Plugin system

- Packs are the one way LM leaves the engine (ADR 0166). `backend.py pack` makes a sim pack from a system file or an opt pack from an opt file under `output/packs`: `pack.json` with the sources and their hashes, the runtime and contract versions, every handle with its unit and reference value, the checks and a digest. A sim pack is written only after it runs on the JavaScript core and agrees with the engine within a relative 1e-6. `backend.py install <target>` installs the packs of every slot of a target into the game's packs folder with `slots.json`, copies the runtimes and runs the target's post step.
- The game bridge plugin has a page, Export: a list to pick the target, with its slots and runtime copies, the systems and deciders, a trial run on the JavaScript core, Make pack, Install to target, the record of installs, and download and upload of packs as zip files. In SCS mode it only downloads. New endpoints `describe`, `trial`, `pack`, `packs`, `targets`, `save_target`, `install`, `download` and `upload`.
- The runtime of the game bridge is split into `runtime/sim`, lm-sim, the cores of the sim contract, and `runtime/opt`, lm-opt, the deciders of the new opt contract: rule, random, rollout through a forecast port, and table. `vendor.py copy sim|opt <folder>` copies one package with its own stamp. See `docs/README_opt_interface.md`.
- The two shipped systems carry `version` and `purpose`; `library/opt/glycemic_activity.opt.yaml` is an example rollout decider.
- The `one_life` plugin, written after 1.3.0, does not ship. ADR 0164 is withdrawn; of ADR 0165 only the decisions on the model tree stay.
- Added the `uncertainty_analysis` plugin. It evaluates one regimen of a model under the distributions of its uncertain parameters, drawn by Monte Carlo or Latin hypercube from one seed, and reports every objective and constraint as a distribution with its quantiles and the probability that each constraint holds. Its page, Uncertainty, shows a histogram per objective and per constraint, and the regimen can be the model's startpoint, a point of its saved Pareto front or set by hand. Endpoints `parameters`, `info` and `evaluate`, at most 5000 samples a call. Its core, `uq_core`, is the interface other plugins build on.
- Added the `robust_optimization` plugin on `uq_core`. Front robustness evaluates the saved Pareto front, or any list of regimens, on one common set of parameter draws and gives each regimen the quantiles of its objectives and the probability that it is Pareto optimal, with empirical attainment surfaces for two objectives. Robust search runs NSGA-II on an aggregate of each objective over the draws, the mean, median, a worst-case quantile or CVaR, and holds each constraint by its mean or by a chance level. Its page, Robust Pareto, draws the front at the medians with quantile whiskers, coloured by the probability of being Pareto optimal, and compares a robust front with the saved one. Endpoints `optimize` and `front_robustness`.
- `PluginContext.fetch_model(path)` returns a fresh, validated model structure outside the model cache, for plugins that simulate a model themselves.
- The view rail accepts the icons `BoxPlotOutlined` and `DotChartOutlined`.
- Added the `care_export` plugin. It converts an LM disease model into a disease model for the game Care for You with a recipe file: names are prefixed, expressions are checked against the subset the game understands, the model's own daily plan becomes the day's routine, and the recipe says which game needs the disease drives and what the care actions do. The output is a model file, a condition template and an import zip. The converted model reproduces the engine on the diabetes model to 7e-6 and on the hypertension and gout model exactly, and the game's own engine reproduces the plugin's evaluator exactly.

### Engine

- The optimization problem a model's `optimization:` block describes is built in its own module, `optimizer_problem.py`: objectives, constraints, decision dimensions and bounds, the decoder from a decision vector to regimen events, the simulation window and the Monte Carlo, algorithm and solver settings. `run_optimizer` builds its search on it and gives the same results as before; other searches can use it without running the optimizer.
- The model tree no longer reads inside a folder with more than 200 subfolders, keeps its file metadata in `output/file_tree_meta_cache.json` across restarts, and the server no longer walks the library at start to count models. The tree used to take close to a minute with tens of thousands of simulation output folders under temp_ directories.

## [1.3.0] - 2026-10-24

### Engine

- Simulation, Monte Carlo and the optimizer advance a model through one `Solver` interface (`reference_engine/src/solver.py`, ADR 0163). Solvers declare capabilities and a registry hands out the one a consumer asks for. The reference solver behaves as before: a snapshot of 33 simulation, Monte Carlo and optimization cases hashes the same as it did before the change.
- Two further solvers ship. `fast` runs the same equations over a flat list of values and reproduces the reference solver exactly, about 2.3 times faster. `numba` compiles the whole run when numba is installed, about 3 times faster once compiled, within a relative 1e-9 of the reference solver, and hands a run it cannot reproduce exactly to `fast`. A conformance suite runs 101 models under each solver. Choose one with `--solver`, the environment variable `LM_SOLVER`, `solver:` in an optimization block, or the toolbar.
- The schedule semantics are a pure input signal (`InputSignal`, `compute_inputs`, `apply_inputs`, `input_trajectory` in `schedule_runner.py`) that every solver reads, and a run returns one result form, `Trajectory`, which names its solver. Reading the schedules once instead of at every step makes an optimization several times faster. Every solver can take a snapshot of a run and restore it.
- `GET /api/solvers` lists the solvers and their capabilities. `POST /api/simulation/start` takes an optional `solver`, and simulation, session and optimization results carry `solver`.

### GUI

- The simulator workbench is a core and modules (ADR 0163). The core holds the model library, the run settings shared by simulation and optimization, the saved session of a model, a runtime lock, navigation and an event bus. The simulation and the optimization each bring their own state and logic as a module, the overview and the model editor work on the core, and a view reads another view only through its module. A view is a file named `*View.tsx` that the registry finds at build time. These views run in the same page as the workbench; a plugin that must run in isolation is still a bundle plugin hosted in an iframe. On the first visit to a model whose file sets `simulation.mc.runs` above 1, the number of runs is now taken even without an optimization block.
- The model editor has a button on the view rail at all times. All rail buttons, views and plugins alike, can be dragged into any order, and a right-click on the rail shows or hides each of them. The order and the hidden buttons are remembered in the browser.
- The toolbar has a solver selector when the backend offers more than one solver. The choice is remembered in the browser and sent with every simulation and optimization.
- Toasts and confirmation boxes are drawn again. antd 5 draws `message`, `notification` and `Modal.confirm` through a render call that React 19 removed, so the notice after Copy link, an upload, a download or a finished run was never shown, and neither was the reason of a failed upload or download. `main.tsx` now hands antd the React 19 render, which is what `@ant-design/v5-patch-for-react-19` does.
- The tips of the view rail no longer take the pointer. The tip of the tree toggle opened over the Run button, kept itself open when the pointer moved onto it, and swallowed the first click on Run.
- Reload clears the simulation results and the plan comparison along with the session, as its tip says it does.
- A run of several plans fills the Points count and the step counter of the progress strip, which stayed at 0 and `step 0/1440`.
- The end-to-end spec of the simulation waits for the model tree the way the other specs do, instead of a fixed 15 seconds that a busy backend could exceed.

- The About box links to the Life Matters project page and to the author's page, next to the two repositories.

## [1.2.0] - 2026-10-18

### Breaking changes

- `GET /api/models/{name}` answers with `{success, data}` only. The same content used to be repeated at the top level next to `data`, and anything that read `variables`, `equations` and the rest from the top level of the answer has to read them from `data`. The GUI and the plugins already did.
- The block of a model that sets the simulation is `simulation` only. The key `simulator`, an old alias, is no longer read by the loader or the command line, no longer written when a model is exported, merged or created, and no longer returned by the model API. No model in the library used it. The internal attribute of the model object keeps its name.

### Plugin system

- A bundle page can send `lm-filter-models` so that the model tree shows only the models it names, with the folders that hold them opened and a bar that names the filter and clears it, and `lm-open-plugin` to switch to another bundle plugin with the ticked models kept. The filter stays when the view changes, so models found in one plugin can be ticked and used in another. Corresponds to ADR 0159.
- Added the `body_map` plugin, a paper-doll body that shows where the ticked models act. Each model is placed on one of fifteen organs from the words in its tags, path and name, using the keyword lists in `plugins/body_map/sites.yaml`, and a scenario lights up the organs of the components it imports. Nine everyday inputs, air, food, work stress, study and social life, sleep, smoke and alcohol, medication, commute and exercise, are placed the same way.
- In the Body Map, organs and inputs can be picked several at a time with a switch between all of them and any of them. The picks filter the model tree to the models of the library that point to them, a button ticks the first twelve, a button opens Compose, and following a model, an organ or an input dims the rest and draws dashed lines from the inputs to the organs. The `search` endpoint takes a list of `picks` and a `mode`.
- VE Graph draws several ticked models together. Variables with the same name are one node, marked with a dashed ring, equations stay separate and take the color of their model, and the legend lists the models. The `graph` endpoint takes `paths` as well as `path`, loads models without validation so that components which read each other's variables can be drawn together, and skips and reports a model that cannot be loaded.
- Plugin manifests carry their own version, independent of the engine's, and the three plugins start at 0.1.0. The icon name `UserOutlined` can be used in `ui.icon`.

### Testing

- Added three end-to-end regression specs in `gui/e2e/specs`, for the model tree and the session area, the view rail and the three plugins, and the backend answers the page depends on, including that the server keeps answering while the file tree is built. A shared `helpers.ts` finds the models directory and waits for the tree.
- Added a check for props that a component declares and never uses, `gui/scripts/find-unused-props.mjs` read by `test_verification/test_gui_prop_wiring.py`. It finds the kind of loss that hid the cross of the session rows, where a handler is still passed down but nothing draws its control, and a prop that is meant to stay unused is listed with its reason.

### Scripts

- Added `stop.sh` and `stop.cmd`, plain shell and batch scripts that stop whatever is listening on the backend and GUI ports together with the processes it started, so a Ctrl+C that left a process behind no longer blocks the next start. Only a process that listens on a port is stopped, so a browser connected to the backend is left alone, and `--list` shows what is listening without stopping anything. They replace `scripts/kill_ports.py`, which also stopped programs that were merely connected to the port and left the processes under the one it stopped running.

### GUI: model tree

- The list view shows the title of a model with its folders on a second line, sorted by title, and is available while ticking models for a plugin or editing the library, with the checkboxes there. It was hidden in those modes. Corresponds to ADR 0159.
- The search box matches the path of a model as well as its title, and a count of matches is shown under it. Three locale keys are added in four languages.

### GUI: links to a model and a plugin view

- The address bar follows what is open, so a link opens a model on a tab. A link has the form `/model/<model path>/<tab>`, for example `/model/papers/lm_format/banister/banister_validation.yaml/sim`, where the tab is `overview`, `sim` or `opt`, and the path is the key the model tree already uses. Opening a link loads that model on that tab, with the simulation or optimization mode set to match, and takes the place of the model restored from the last visit. Changing the model or the tab writes a new address, and back and forward move between them. Models imported into the session exist only in the visitor's browser and get no link. The server needs no new route, because Nginx (`try_files`) and the Vite dev server already answer every path with `index.html`. The paths are read and written by `gui/src/core/urlRoute.ts` and `useUrlSync.ts`, without a router library. Corresponds to ADR 0160.
- A plugin view has a link too: `/model/<model path>/plugin/<plugin id>` with the model selected, or `/plugin/<plugin id>` with none. For a plugin that takes several models, `?m=<model path>` repeated lists the models ticked in the model tree, and they are ticked again when the link is opened. The state kept inside a plugin page, such as the organs picked in the Body Map, is not part of the link. A link to a plugin the server does not have shows the model tabs.
- A Copy link button in the toolbar above the tabs copies the link of the model and tab that are open. Three locale keys are added in four languages.

### Fixes

- A model imported into the session could not be removed, because the cross of a session row was lost when the model tree was split into its own component, although the handler was still wired. Each session row has its cross again, and uploading a file whose name is already in the session replaces that entry and says so.
- The label of a date error names `simulation.start_date`, the block that models actually use, where it said `simulator`.
- Importing a model file from the model tree always failed. The upload endpoint built its answer by reading `equation` from each equation, an attribute that stopped existing in the rename of 2026-08-09, so every upload ended in a 500, which the page could not parse and so showed nothing useful. The endpoint now answers with the same serialization as `GET /api/models/{name}`, and the page shows the reason when an upload is rejected.
- Downloading a model from the optimization page failed with a 422 when no optimization had been run, or when "with results" was unticked, because the request then left out `results` and the endpoint required it. The endpoint now treats `results` as optional and exports the model as it is when it is left out, which also lets a model with no optimization block be downloaded, and the page shows the reason when a download is rejected, where it used to do nothing. Embedding results into a model with no optimization block is still refused.
- Starting the backend and loading the page no longer stall for minutes when the model library holds thousands of models. Startup loaded every model file only to log a few names, and nothing used the result, so it now counts the files. The file tree, the model list and the plugin endpoints used to do their work on the event loop, where one slow request stopped every other request, even the health check, so they now run in worker threads. The file tree keeps the metadata of each file until the file changes and builds from directory entries, which takes the second and later loads from seconds to under one second. The model list is kept for 60 seconds and requests that arrive during a scan share it, with `?refresh=true` to skip it. With 2097 models the backend answers 2 seconds after it starts and the page shows the tree in about 2 seconds.
- The search box of the model tree now filters the tree view. It used to filter only the list view, so it had no effect in the tree view and in every view with checkboxes.

## [1.1.1] - 2026-10-13

### Plugin system

- Removed the three demonstration plugins. A template for a bundle plugin, with a manifest, a backend and a page, is in `docs/plugin_template/`, outside the folder that is scanned for plugins, together with a short guide. A test checks that the template loads, serves its page and answers its endpoint.

### Fixes

- The simulation chart no longer fails with a stack overflow when a run holds hundreds of thousands of points, such as a year of hourly steps with several plans and Monte Carlo repeats. The chart took the range of its values with `Math.min(...values)`, which passes every value as an argument and throws a `RangeError` past the argument limit of the engine, so the chart of a model with many plans stayed blank. The range is now computed in a loop.
- The Pareto, regrouping and progress charts and the solution summary used the same spread form on lists bounded by the population size. They now use the same loop based helpers, so a large population cannot trigger the failure either.

### Documentation

- `docs/ui_guidelines.md` has a rule against spreading series that may hold simulation points into `Math.min`, `Math.max` or `push`, with the helpers to use instead.
- The README opens with a screenshot of the optimization page.

## [1.1.0] - 2026-10-13

### GUI: the view rail and bundle plugins

- Added a vertical strip, the view rail, between the model tree and the main area. Overview, Simulation and Optimization moved from the horizontal tab bar onto it as buttons with their own icons, a line follows them, and each plugin that declares `ui.type: bundle` adds one button below it. The horizontal tab bar is removed, and the model tree's collapse button moved to the top of the strip. Editing the model library adds a button above the line, closes any open plugin view, and locks the other buttons while it is open. The built-in buttons keep their `center-tab-*` test ids. Corresponds to ADR 0157.
- A plugin view covers the main area in an iframe that is told the selected model, the theme and the language by `postMessage`, so a plugin page can follow the GUI.

### GUI: plugin multi-selection and button order

- A plugin whose manifest sets `ui.model_selection: multi` turns the model tree into checkboxes while its view is open, and its page receives the ticked models in the `models` field of `lm-init`. The tree header shows the count and a button to clear the ticks. Corresponds to ADR 0158.
- A multi-select plugin page can send `lm-set-models` to ask the host to tick given models in the tree, which the sample list of Model Compose uses. Corresponds to ADR 0158.
- The plugin buttons in the view rail can be dragged into a new order, which the browser remembers. Plugins not in the saved order follow in the order of `ui.order`.

### Plugin system

- Added `PluginContext.load_model(path, validate=False)` for models that cannot stand alone, which bypasses the model cache both ways, and the property `PluginContext.models_directory`.
- Added two plugins, `ve_graph`, a draggable graph of the variables and equations of the selected model, and `model_compose`, which joins ticked models through their shared variables, flags variables written by more than one model, and merges the ticked models into a new file through `POST /api/merge`. Model Compose also has a sample list of ready-made combinations that are checked against the model library before they are offered, and models that share nothing drift freely. Each plugin has a `docs/` folder.

- Added the plugin UI type `bundle`: a plugin ships a folder of static files, served at `/api/plugins/{id}/bundle/{path}` with a path-containment check, and needs no CDN or in-browser compilation. Manifests may declare `contract_version: 2`; manifests without it behave as before.
- Plugin backends may define `endpoint_<name>(inputs)` methods, called as `POST /api/plugins/{id}/<name>`; an unknown or malformed name returns 404, and an error raised inside a plugin returns 500.
- Added `PluginContext.load_model(path)`, which reads a model by its path relative to the models directory with imports resolved, and refuses absolute paths and `..`. The model serialization shared with `GET /api/models/{name}` moved to `src/model_serialization.py`; the route's output is unchanged.
- Added three demonstration plugins in `plugins/demo/` and a guide for writing a bundle plugin, `plugins/README_bundle_plugins.md`.
- Added `test_verification/test_plugin_framework.py`.

### Fixes

- `POST /api/merge` returned 500 in SCS mode when the merge succeeded, because the route passed the merged model object to the YAML writer. It now returns the merged model as plain data, in SCS mode for download and in write mode as before.
- The pages of bundle plugins, including the three demo plugins, were ignored by the `dist/` rule of `.gitignore` and missing from clones. They are now tracked.
- The view rail is wider, so a long label such as Optimization is no longer broken in the middle of the word when its button is active.

## [1.0.0] - 2026-07-26

### LM format execution semantics: Regimen, Schedule, Plan

- A Regimen adopts the K×4 structured input-scheduling scheme, expressing time, intake amount, execution days, and validity period as four separate dimensions, replacing the earlier single event list, corresponding to ADR 0038.
- `simulation.schedules` and `simulation.plans` coexisted for a while, with `plans` taking priority and mixing the two forbidden in `papers/`, corresponding to ADR 0087; this was later enforced further down to the location level, with simulation fixed to `plans` and optimization fixed to `optimization.startpoint`, corresponding to ADR 0109, superseding ADR 0087.
- Introduced `simulation.plans`, supporting multiple pre-defined simulation plans in the YAML, so a single run produces multiple curves at once, corresponding to ADR 0076.
- The Optimizer's schedule granularity is split into three tiers, T2 (time window), T3 (weekday pattern), and T4 (start date), corresponding to ADR 0080; the evaluation time window can be set independently of the simulation configuration, corresponding to ADR 0083.
- `optimization.schedules` was unified into a single list format merging decision variables and fixed background quantities, corresponding to ADR 0088, later superseded by ADR 0109's location convention.
- The simulation and optimization Regimen execution paths were merged into the same `_apply_regimens` implementation, removing the previously duplicated `_apply_regimen_events`, corresponding to ADR 0054; Plan/Schedule parsing converged to a single source of truth in the backend's `self.plans`, with the frontend no longer re-parsing the YAML, corresponding to ADR 0110.
- Removed the `second` step-size unit, unifying the simulation step size to three tiers, minute/hour/day, corresponding to ADR 0090; `Simulation.step()`'s input argument unit convention was set to seconds, corresponding to ADR 0096.
- `daily_inputs`, `_apply_schedules`, and the GUI-side manual-override state layer were cleaned up together as leftover code once plans became mandatory, corresponding to ADR 0115.
- The internal implementation was renamed from `regimen_runner.py` to `schedule_runner.py`, with the API contract's field names unchanged, corresponding to ADR 0116; the API/YAML concept-level naming ultimately kept `regimen`, while `optimization.results.reference` was renamed to `recommended` and the intermediate decoding dictionary was removed, corresponding to ADR 0117.
- The terminology, data model, and Monte Carlo interaction for multi-plan simulation were finalized around the Plan concept, corresponding to ADR 0073.

### Optimizer and Monte Carlo

- The Monte Carlo probabilistic-simulation architecture landed: `parameter` supports a distribution expression, the engine supports multiple runs, and the frontend renders the Monte Carlo result distribution as semi-transparent curves, corresponding to ADR 0045.
- The Optimizer was changed to an asynchronous job system, paired with real-time frontend progress display, corresponding to ADR 0049; the optimization algorithm's parameters converged to three presets (fast/standard/fine) linked to a slider UI, corresponding to ADR 0067.
- `optimization.results` was changed to an inline design, paired with a stateless backend service architecture, corresponding to ADR 0069.
- Fixed a bug where the optimization inner-loop Monte Carlo was silently zeroed by `reset_simulation()` when `runs>1`, which had affected the output correctness of 19 paper models; the same batch decoupled the Opt tab's MC controls from the Sim tab, corresponding to ADR 0130.
- Added concurrent-resource protection: optimization jobs and simulation sessions each get their own global cap, returning 503 directly at the routing layer once exceeded, corresponding to ADR 0129.

### The simulation execution core and the CLI

- Fixed a state-pollution issue caused by reusing the asteval Interpreter, switching to rebuilding the Interpreter on every simulation rather than calling `symtable.clear()`, corresponding to ADR 0024; the asteval sandbox execution approach was confirmed as an irreplaceable core safety constraint, forbidding a direct substitution with Python's native `eval()`, corresponding to ADR 0070.
- Equations moved from step-by-step runtime asteval parsing to precompiling into a Python function at load time, corresponding to ADR 0068.
- The CLI was upgraded from an internal batch-running tool into a formal, publicly released interface aimed at AI and automation scenarios, corresponding to ADR 0091 and ADR 0101, revising the earlier "GUI-only, dropping the CLI" position, corresponding to ADR 0072.
- The Sim execution core was merged between the CLI and GUI into a shared `advance_steps`, with the CLI also gaining `--mc-runs`/`--seed` capability, corresponding to ADR 0113; the CLI-side MC command-line flags were later removed, with MC configuration becoming read-only via YAML's `simulation.mc`, unified with the `optimization.mc` pattern, corresponding to ADR 0114, revising ADR 0113.
- Date and time fields moved to upfront validation, eliminating several previous silent fallbacks via `except: pass` in the code shared by the CLI/GUI, corresponding to ADR 0118; the Sim run-log content generation was merged into a shared core, with the CLI/GUI each responsible only for their own output channel, corresponding to ADR 0119.
- Added a `last_error` field to `LoaderEngine.fetch()`, so the `Loader`/`Validator`'s specific error messages are no longer swallowed into a bare `None`/`False`, corresponding to ADR 0124.
- Fixed two fidelity issues in Opt startpoint parsing: the seed had been hardcoded, and `date_range` had been silently dropped under T4 mode; the same batch added a frontend fidelity test, corresponding to ADR 0112.
- Result Exchange settled on CSV as the universal data-exchange format and YAML as the unified model-download format, corresponding to ADR 0094.

### GUI: session management, deployment, and interaction

- Session management went through several rounds of refinement: model import became an atomic upload, `useSession` was separated from the main state, `userEdited` is tracked independently, and dirty detection under a warm-start scenario plus Opt isolation for an inactive model were filled in progressively, corresponding to ADR 0077 and ADR 0089; the earlier lock-based model-switching and refresh mechanism was first replaced by the separated architecture, corresponding to ADR 0082, and later the lock mechanism was removed entirely in favor of freely switching models plus a double-arrow running indicator, corresponding to ADR 0085.
- Added an SCS mode for multi-user cloud deployment, protecting write operations and coordinating with frontend behavior, corresponding to ADR 0078; the GUI session gained an automatic 30-minute-idle destruction, paired with a background periodic sweep task, as a P0 requirement for public deployment, corresponding to ADR 0128.
- Sim and Opt were fully separated at the data-type level, with `InputEvent`/`OptInput` each independent and a new `OptSetupTab` component added, corresponding to ADR 0084; the workspace layout was fixed to a 4:6 percentage split, corresponding to ADR 0079.
- Added LM Score as the core healthy-lifespan metric, distinguishing recoverable from irreversible modes, corresponding to ADR 0081.
- Report export was reworked into consolidated Sim/Opt data plus independent per-plan PNG downloads, replacing the earlier whole-page-screenshot-only approach, corresponding to ADR 0122; Sim export changed to a ZIP of per-variable CSVs when there are multiple plans, corresponding to ADR 0108.
- Added a Pareto Regroup panel, supporting choosing any objective/decision variable for the axes and grouping, with a decision-variable-label bug fixed in the same batch, corresponding to ADR 0140.
- Early UI scaffolding was built up progressively: the Simulator's two-column layout, the left panel's accordion, the toolbar's validate-to-run action flow, the i18n locale-file scheme, client-side state persisted via localStorage, unifying the Sim/Game top bar, the relative font-size system, rounded-corner card panels with drag-to-reorder blocks, toolbar simplification, and layered display in the runtime log panel, corresponding respectively to ADR 0001, 0002, 0003, 0004, 0005, 0007, 0013, 0071, 0095, 0093.
- The disclaimer's placement and presentation rules, unifying the app's name to Life Matters, layering the About dialog's contact info into the project repository and the author's email, and Models being runnable directly from the GUI's file tree, correspond respectively to ADR 0019, 0020, 0021, 0023.

### The testing and validation system

- The three-tier validation framework was finalized: tier 1 numerical precision, tier 2 literature benchmarking, tier 3 optimization plausibility, corresponding to ADR 0056.
- Added the repository's first automated regression test suite, pinning down Sim/CLI consistency and a Monte Carlo determinism bug, corresponding to ADR 0111.
- The test outline and test report were consolidated into an outline-plus-report pair, moved to `models/test/`, replacing the previously scattered validation documentation and model checklist, corresponding to ADR 0123.

### Project structure

- Renamed the top-level directories, unifying `sim_cli`/`sim_engine`/`sim_gui` into `cli`/`reference_engine`/`gui`, reorganizing `docs/` accordingly, and renaming the `SimulatorEngine` class to `ReferenceEngine`, corresponding to ADR 0121.
- Finalized the boundary rule between public and internal documentation: `docs/` is published publicly, `go/` is internal and not published, corresponding to ADR 0055.
- Split the game frontend into an independent repository and settled each app's own UI architecture, corresponding to ADR 0060; confirmed no user-account system would be built, with intermediate results staged in a temporary directory, corresponding to ADR 0061.

---

- [ ]  Edit on submission day
    - [ ] Change the heading above from `[Unreleased]` to `[1.0.0] - YYYY-MM-DD`, and tag the corresponding commit with `git tag v1.0`.
