# 0174 — Models Selected Together Run as a Composition

**Date**: 2026-12-08
**Status**: ✅ implemented, first part of 2.1

---

## Background

A project ran one model file. To run several models together, a scenario file that imports them was written by hand, or the model editor and the plugin Compose copied the content of the ticked files into a new file. Ticking models was possible only while a plugin that takes several models was open, and the ticks belonged to that plugin. The simulation and optimization settings were those of the one file.

## Decision

**1. A composition is a scenario file that is not written.** Two models or more selected together are a composition. Its members are imported in their order. Its simulation settings, step and dates, come from one member, its plans from one member, and its optimization block from one member: the blocks as that member runs with them when opened alone, imports included. Its output variables are those of every member, in member order. Saved, the same data is a scenario file the engine loads in the same way, so the composition the interface runs and the file are one thing.

**2. The backend builds and resolves it.** `POST /api/composition` takes the members and, for each block, the member it comes from, `""` for none, or nothing for the first member that has it. It answers with the composition as data and as YAML, the sources it took, which blocks each member has, the variables that equations of more than one file update, the variables two members declare with different types, and the resolved model. A model given as data is loaded with `ModelStructure.load_model_data` and `LoaderEngine.fetch_data`, read as a file at the root of the models directory would be; `LoaderEngine.merged_data` gives the blocks of a member. `POST /api/simulation/start` and `POST /api/optimizer/run_yaml` take the data in `model` instead of a file name.

**3. A conflict is shown, and a type conflict stops the run.** A variable updated by more than one file is flagged and the composition runs, each such variable updated more than once a step. A variable two members declare with different types is flagged with the two members, and the composition cannot run.

**4. One selection per project.** A click in the model library selects one model. Ctrl or Cmd with a click adds a model to the selection or takes it out; Shift with a click adds the models between the last one clicked and this one, as the library shows them. A switch in the header of the library shows a checkbox on every model. With two models or more the project opens their composition, and the library marks every member. A plugin that takes several models gets the models selected, and a plugin that asks for models selects them. A model imported into the browser session is not a file and cannot be a member.

**5. The composition bar.** Under the model toolbar of Overview, Simulation and Optimization, a bar shows the members in order, dragged into another order or taken out by their cross, the member each of the three blocks comes from, the conflicts, and a button that saves the composition as a scenario file under the models directory, or downloads it on the online demo. Downloading the model downloads the composition as its scenario file. The model picker names the members, and lists the compositions the project opened ([ADR 0175](0175-2026-12-08_sim_model-editor-on-the-selection-and-history.md)). With two models or more selected, a button Compose in the library opens them in the model editor, where the bar saves them.

**6. Settings go with the selection.** A composition is known by its set of members, so selecting the same models again finds its session; the order and the sources are kept with the project. When the selection changes, the settings edited by hand on what was open go to the new composition, unless that set has a session of its own; the plans, events, objectives and constraints that refer to a variable the new composition lacks are listed and removed after a confirmation, and an optimization result found for the old settings is dropped. Changing the member a block comes from reloads the composition, after a confirmation when its settings were edited by hand, because they are lost.

**7. Links.** `/composition/<tab>?m=<path>&m=<path>&sim=<path>&plans=<path>&opt=<path>` opens a composition with its sources, and `/composition/plugin/<id>?m=...` a plugin with it. A plugin link of 1.x that names models with `m` selects them. One model selected is named in the path only.

**8. Copying files into one is gone.** The merge button of the model editor, the merge of the plugin Compose and `POST /api/merge` are removed: import is how models are put together, and a composition saved as a scenario file is the file that names them. Compose keeps showing how the selected models are joined through their shared variables.

## Scope of impact

- New: `reference_engine/src/routes/composition.py`, `gui/src/core/composition.ts`, `gui/src/components/Simulator/useComposition.tsx`, `gui/src/components/sim_tab/CompositionBar.tsx`, `test_verification/test_composition.py`, `gui/src/core/composition.test.ts`, `gui/e2e/specs/regression-composition.spec.ts`.
- Changed: `model_structure/loader.py` reads a file apart from resolving its imports; `loader_engine.py`, `reference_engine.py`, `session_manager.py`, `optimizer_engine.py` and the simulation and optimizer routes take a model as data; `routes/files.py` loses `/api/merge`; `useFileTree.ts` loads a composition; `useCore.ts` holds the members, the sources and the switch and keeps them in `sim_persist`; `Simulator/index.tsx` has one selection for the library, the plugins and the links; `SimModelTree.tsx` selects with Ctrl, Shift and the switch; `useUrlSync.ts` and `urlRoute.ts` write and read composition links; `useSimulation.ts` and `useOptimizer.ts` send a composition as data; the run buttons stay off for a composition that cannot run; the model editor loses its merge button and dialog; the plugin Compose loses its merge button, its endpoints `suggest_output` and `check_output`, and their tests; the locales gain `sim.combo.*` and `sim.tree.pick_many` and drop the merge strings.
- Not changed: the merge rules of imports, the solvers, the format of a model file.

## Result

- Two fixtures selected with Ctrl run as one, with the step and dates of the first and the plans of the second, and come back after a reload and from their link.
- The engine and API tests pass, 594, apart from 2 that need a model the library does not have; the unit tests, 40, and the end-to-end specs, 30, pass.

## Open items

- A block of an optimization taken from one member still receives keys the source does not set from the other members, as any import does.
