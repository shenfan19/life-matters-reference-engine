# LM Pack plugin

LM Pack makes the packs through which LM reaches a game, and installs them with the runtimes into the `lm` folder of the game. The packs come from LM files of the model library as they are: a game reads and writes the variables of the model by their own names.

## What to open

| Question | Open |
|----------|------|
| What does a game keep, and how does it get its packs | Section 1 |
| What is in a pack | Section 2 |
| How does a game step a body | Section 3, the sim contract |
| How does a game decide what to do next | Section 4, the opt contract |
| What is checked before a pack is installed | Section 5 |
| Commands and endpoints | Section 6 |

## 1. The lm folder of a game

A game keeps one folder, `lm/`. Two files in it are written by the game: `deploy.yaml`, which names the LM files it needs, and the adapter of the game, which maps the names of the game to variables of the model. Everything else is written by `lm_pack.py deploy` and is never edited by hand.

```
lm/
  deploy.yaml               written by the game: slots and the LM files of the library they come from
  slots.json                slot -> pack id
  packs/<pack id>/          the packs
  runtime/sim/              lm-sim, the code that runs sim packs, with RUNTIME_STAMP.json
  runtime/opt/              lm-opt, the code that runs opt packs, present when a slot holds an opt pack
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

The runtimes are the same code for every game and change only with the plugin. A pack is the data of one body or one decision. `deploy` installs only when every pack passes its checks, removes packs no slot names, and refuses to overwrite a runtime copy that was edited.

The main model of a game, its fictional people and its rules written as equations live in the library under `models/games/<game>/`, beside the shared systems, presets and surroundings they import.

## 2. Packs

| File | Pack | Content |
|------|------|---------|
| `pack.json` | both | The face of the pack, below |
| `model.json` | sim | The LM file with its imports merged by the loader of the engine, without the optimization block |
| `people.json` | sim | For every person file: the values that differ from the system, its seed and its source |
| `opt.json` | opt | The decider, made from the optimization block |
| `report.yaml` | both | Status, checks and sources |

`pack.json` of a sim pack:

| Field | Meaning |
|-------|---------|
| `pack_id` | `metadata.name` and the major of `metadata.version`, for example `care_body@1`; an opt pack adds `_opt` |
| `step_minutes`, `start_date` | From `simulation.step_size` and `simulation.start_date` |
| `inputs` | Every variable of type `input` with its unit, its declared value and its `delivery`. The delivery is the one the regimens of the file give the input; an input no regimen names is delivered as a total (ADR 0132) |
| `outputs` | The `simulation.output_variables` with unit, bounds and description |
| `plans`, `people` | The ids of the plans and of the people in the pack |
| `signature` | A hash of the names, units and deliveries of the inputs and the names and units of the outputs. Packs of one signature can replace each other, and a snapshot restores across them |
| `versions` | The runtime package, its version and the contract it speaks |
| `sources` | Every library file the pack was made from, with its sha256 |
| `checks`, `status` | Section 5. `draft` when every check passed, `failed` otherwise |
| `digest` | A hash of every file and of `pack.json` without `built_at` and `digest` |

`pack.json` of an opt pack carries `for_sim` and `for_signature`, the sim pack it decides for, and `opt_kind`.

A person file imports the system and changes values only: initial values of states, values of parameters and `simulation.mc.seed`. A person that declares new variables or changes equations is refused; it needs a system of its own. A preset, such as an age group or the severity of a condition, has the same shape and is compiled the same way, so a game can lay several entries of `people.json` over each other to start a subject.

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

The endpoints `deploy`, `build` and `check` of the plugin take the same arguments as JSON. On the online demo they refuse to write. Packs are also kept in `output/packs`.

Tests: `python -m pytest plugins/lm_pack/tests`, which runs `tests/conformance.mjs` for the two runtimes.
