# LM Pack plugin

LM Pack builds portable packs through which LM reaches a game. The packs come from LM files of the model library as they are: a game reads and writes the variables of the model by their own names.

The Reference Engine lists LM Pack in the Export plugin group. Choose one LM system and, only when needed, a few people variants. Its overview shows the complete I/O interface, imported components, equations and plans; channels come from LM `simulation.output_variables` and are not manually selected. Download the Model data pack first, then the generic Sim driver, then the optional Opt decider. The archives use relative `lm/` paths and fixed slots (`body` and `diet`). The Model pack contains `model.json`, `people.json` and its I/O contract. The Sim archive contains the reusable runtime. The Opt archive contains the opt data and runtime plus combined slot metadata. The plugin does not write into game source directories.

## What to open

| Question | Open |
|----------|------|
| What are the three downloaded artifacts | Section 1 |
| What is in a pack | Section 2 |
| How does a game step a body | Section 3, the sim contract |
| How does a game decide what to do next | Section 4, the opt contract |
| What is checked before a pack is installed | Section 5 |
| Commands and endpoints | Section 6 |

## 1. The lm folder of a game

A game keeps one folder, `lm/`. The adapter belongs to the game and maps the game's names to variables of the model. Merge the Model data ZIP first, then the Sim driver ZIP, then the optional Opt ZIP into the game's `lm/` folder. Preserve the game's `adapter.yaml`.

```
lm/
  deploy.yaml               reproducible model and slot selection
  slots.json                slot -> pack id
  packs/<pack id>/          Model data: model.json, people.json and pack.json
  runtime/sim/              lm-sim, reusable code that runs model packs
  packs/<opt pack id>/       Opt decision data, included in the Opt ZIP
  runtime/opt/              lm-opt, reusable decision runtime, included in the Opt ZIP
```

```yaml
slots:
  body:
    sim: games/care/care_body                    # a system file of the library
    people: [games/care/people/paternal_grandpa] # person files compiled into the pack
  diet:
    opt: games/care/care_body                    # an LM file with an optimization block
    for: games/care/care_body                    # the sim slot source it decides for
```

A game that needs facts of the world, points of `models/history/points` or cells of the world grid, names them under `facts` (ADR 0180):

```yaml
facts:
  points: [history/points/england/england_1315]   # points, each written with its imports merged
  cells:                                          # [lon, lat, from, to]: the centre of a cell of the grid and a span of years
    - [32, 30, 150, 190]
```

`deploy` writes them into `lm/packs/facts/`: one LM point model a file, named by the point or by the cell and its first year, such as `grid_e32_n30_150.yaml`, and `pack.json` with the entries, the size of a grid cell and the sha256 of every library file used. The entry of a point carries its `anchors` and `calibration_target` from `models_bin/grid/calibration/anchors.yaml` of the library repository (ADR 0181). A cell is exported by `plugins/history/export_point.py`. The check loads every file in the engine. The facts pack is no slot and is not listed in `slots.json`; the game reads its files with its own tools.

The runtimes are the same code for every game and change only with the plugin. A Model pack is the data of one body and its selected people variants; an Opt pack is one decision. The plugin builds in an isolated temporary directory and returns artifacts only when their checks pass.

The main model of a game lives directly in `models/games/<game>/`. The plugin looks for people variants only under that game's `people/` directory; shared implementation models belong in subdirectories such as `components/`.

## 2. Packs

| File | Pack | Content |
|------|------|---------|
| `pack.json` | both | The face of the pack, below |
| `model.json` | Model | The LM file with its imports merged by the loader of the engine, without the optimization block |
| `people.json` | Model | For every selected people file: the values that differ from the system and its source |
| `opt.json` | opt | The decider, made from the optimization block |
| `report.yaml` | both | Status, checks and sources |

`pack.json` of a sim pack:

| Field | Meaning |
|-------|---------|
| `pack_id` | `metadata.name` and the major of `metadata.version`, for example `care_body@1`; an opt pack adds `_opt` |
| `step_minutes`, `start_date` | From `simulation.step_size` and `simulation.start_date`; `month` is a fixed 30 days and `year` a fixed 365 days, matching the Reference Engine |
| `inputs` | Every variable of type `input` with its unit, its declared value and its `delivery`. The delivery is the one the regimens of the file give the input; an input no regimen names is delivered as a total (ADR 0132) |
| `outputs` | The `simulation.output_variables` with unit, bounds and description |
| `plans`, `people` | The ids of the plans and of the people in the pack |
| `signature` | A hash of the names, units and deliveries of the inputs and the names and units of the outputs. Packs of one signature can replace each other, and a snapshot restores across them |
| `versions` | The runtime package, its version and the contract it speaks |
| `sources` | Every library file the pack was made from, with its sha256 |
| `checks`, `status` | Section 5. `draft` when every check passed, `failed` otherwise |
| `digest` | A hash of every file and of `pack.json` without `built_at` and `digest` |

`pack.json` of an opt pack carries `for_sim` and `for_signature`, the sim pack it decides for, and `opt_kind`.

A people file imports the system and changes values only: initial values of states, values of parameters and `simulation.mc.seed`. A people file that declares new variables or changes equations is refused; it needs a system of its own. Multiple people entries can be combined to start a subject.

## 3. The sim contract, version 2

Messages are JSON and carry `v: 2`. In JavaScript the core is `new LMCore({ model, pack })`.

| Method | Message | Content |
|--------|---------|---------|
| `hello()` | hello | Runtime version, pack id, signature, step, inputs, outputs, plans |
| `init(msg)` | init, answered by outputs | Subjects: `id`, `plan` (default the plan with the id `default` when the pack has one, `null` for none; a file can keep an example plan first for runs in the engine and a plan `default` for the game), `seed`, `overrides` by variable name, `clock` with `start_date` and `minute_of_day` |
| `add(subject)`, `remove(id)` | | One subject more or less without clearing the others |
| `step(msg)` | step, answered by outputs | `minutes`, and per subject `writes`: `{var, value, source}` |
| `read(ids)` | outputs | The outputs now, without moving time |
| `snapshot(id)`, `restore(snap)` | snapshot | The whole state of a subject; restores into a core of the same signature |

```json
{ "v": 2, "kind": "step", "minutes": 5, "subjects": [
  { "id": "p1", "writes": [ { "var": "medication_dose", "value": 1, "source": "player" }, { "var": "asleep", "value": 0, "source": "event" } ] } ] }
```

```json
{ "v": 2, "kind": "outputs", "subjects": [ { "id": "p1", "t": 1440, "outputs": { "sugar_level": 0.62, "dm_glucose": 151.3 }, "warnings": [] } ] }
```

- Only inputs are written. A write to any other name is dropped with a warning.
- Delivery comes from the pack. A total is spread over the internal steps of the call and added to what the plan gives the same input in that step, as two regimens on one input add in the engine. A total written in a call shorter than a step waits for the next step that runs. A level holds for the window of the call; of several levels in one call, the source of highest priority wins: player, opt, event, plan.
- When the writing stops, an input returns to its plan, or to its declared value when no plan controls it.
- Outputs are the values of the output variables in the units of the model. A game that wants a level from 0 to 1 reads an output the system computes with a conversion equation.
- Every internal step follows LM format section 3.3, with the schedule rules of the engine for plans. There is no randomness.

## 4. The opt contract, version 2

A decider answers what to do next. It reads a decide message and returns a choices message, and never changes a body. The adapter of the game merges what it chose with the other writes before the core steps.

| Message | Content |
|---------|---------|
| decide | `t`, `seed`, subjects with `outputs` and optionally `candidates`, each `{id, writes}`; optionally a `world` |
| choices | Per subject `choice`, its `writes`, and `scores`, per candidate the vector of objective values, `null` when a constraint is broken; optionally a `world`; `warnings` |

| Kind | What it does | opt.json |
|------|--------------|----------|
| rollout | Tries every candidate over the horizon through the forecast port and takes the best feasible one | `objectives`, `constraints`, `decisions`, `horizon_minutes`, `max_evaluations` |
| weighted | Draws a candidate by its `weight`, from the seed, the time and the subject | |
| table | Reads the choice off a table keyed by bins of the outputs, made offline | `bins`, `table`, `default` |
| rule | Calls a function the host supplies | `rule`, `params` |

An opt pack made by this plugin is a rollout decider taken from the optimization block of an LM file (LM format section 6):

- `objectives` and `constraints` are those of the block, each a variable with a `metric` over the horizon, `final`, `max`, `min` or `mean`. A constraint without a metric must hold at every step. Objectives are compared in their order, the first deciding and the next breaking a tie; a maximized objective is negated.
- `decisions` are the regimens of `optimization.startpoint` with `optimize.value [lo, hi]`, each with a grid of values from lo to hi, three by default. When the adapter offers candidates, they take the place of the grid.
- `horizon_minutes` is the span from `optimization.start_date` to `end_date`.

The same block is what the optimizer of the engine searches offline, so a choice made in a game and an optimization run in the engine judge by the same objectives.

`forecastFromCore(core)` is the forecast port: it gives the writes of a candidate in the first step, steps the subject one step at a time to the end of the horizon, collects the outputs of every step and restores the subject.

## 5. Checks

| Check | Pack | Passes when |
|-------|------|-------------|
| runs | sim | lm-sim runs the pack for a day, at least thirty steps, on the first plan of the file, the one the engine runs, with numeric outputs and no warning |
| parity | sim | Every variable after that day agrees with the LM Reference Engine running `model.json` over the same span, within a relative 1e-6 |
| parity of each person | sim | The same with the values of the person |
| decides | opt | lm-opt decides at the start of the first decision window on the grid, and the body is unchanged afterwards |

## 6. Commands and endpoints

```
python plugins/lm_pack/lm_pack.py deploy <game lm folder>
python plugins/lm_pack/lm_pack.py build <library path> [--people <path> ...] [--opt] [--out <folder>]
python plugins/lm_pack/lm_pack.py check <game lm folder>
```

The GUI calls `catalog` to list root-level LM systems, then `model_overview` for the flattened I/O and component summary and the people files under `people/`. `download_model_pack` builds the selected Model data; `download_sim` returns the generic Sim runtime; `download_opt` builds the selected model's Opt data and runtime, with the selected people paths in its matching slot metadata. The GUI download flow does not write into a game checkout. CLI deploy/build packs are also kept in `output/packs`.

Tests: `python -m pytest plugins/lm_pack/tests`, which runs `tests/conformance.mjs` for the two runtimes.
