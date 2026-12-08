# 0169 — Projects as Tabs, in Panes That Split

**Date**: 2026-12-08
**Status**: ✅ implemented, first part of 2.0

---

## Background

The workbench held one selected model, one set of run settings and one saved state for the whole page. The browser kept that state under `sim_persist` and `lm_model_sessions`, both keyed by the page and, for sessions, by the model. Two models could not be open at the same time, and a model opened twice shared one session.

## Decision

**1. A project is one tab of the workbench.** A project holds what the page held before: the selected model, the run settings, the session of every model it opened with its plans, regimens, objectives and optimization results, the curves of the last run, the open folders and the mode. Each project is a whole workbench, with its own model tree view, view rail, views and plugin pages. The model tree itself is fetched once and shared.

**2. Each project keeps its state under its own keys.** `lm_p:<id>:sim_persist` and `lm_p:<id>:model_sessions` replace the two page keys. The same model opened in two projects has two sessions. The first load of 2.0 moves the two 1.x keys into a first project. Setting saved state aside after a load that did not settle, and bringing it back, covers the keys of every project.

**3. The workbench is a layout of panes.** `lm_workbench` holds the list of projects with their names, a tree of panes and the pane in front. A pane shows the tabs of some projects, one at a time; a split lays panes side by side or one above the other, with a share for each. A tab is dragged within its tab bar to reorder it, onto another tab bar or the middle of another pane to move it there, and onto an edge of a pane to split that pane and put the tab on that side. A split in the direction of its parent becomes a sibling in the parent. The line between two panes is dragged to resize them. A pane left without tabs goes, and a split left with one pane gives way to it.

**4. Every project stays mounted.** The projects are drawn in one layer over the panes and placed on the pane that shows them. Moving a tab or switching tabs neither restarts a project nor stops its run.

**5. The pane in front drives the page.** Its project writes the address bar, so a deep link names a model and view of that project, and a link the page is opened with belongs to the project in front at load. The status bar shows its model and its run. The backend health check pauses while any project runs.

**6. A project is saved to a file and opened from one.** The tab menu saves a project as `<name>.lmproject.json`, format `lm-project` version 1, with the engine version, the saved selection and layout, the sessions of its models and the last curves. Opening such a file adds a new project with that state. A file of another format or a newer version is refused.

**7. The tab menu** renames, duplicates, saves, splits right or down, and closes a project. Closing asks first and removes what the project keeps in the browser. The workbench always holds at least one project.

**8. Canvas charts draw again when their size changes.** The simulation chart, the optimization progress chart, the Pareto chart and the Pareto regrouping chart redraw when the canvas is resized, which includes a project tab that is shown again after it was in the background.

## Scope of impact

- New: `gui/src/core/projectStore.ts`, `gui/src/components/Workbench/Workbench.tsx`, `gui/src/components/Workbench/ProjectView.tsx`, `gui/src/core/useElementSize.ts`, `gui/src/core/projectStore.test.ts`, `gui/e2e/specs/regression-workbench.spec.ts`.
- Changed: `App.tsx` draws the workbench instead of one simulator and no longer holds model state; `readSP`, `writeSP`, `readMS`, `writeMS`, `useSession`, `useFileTree`, `useCorePersistedUI`, `useUrlSync`, the simulation module and the optimizer take the project; the core carries `projectId` and `focused`; `savedState.ts` finds the keys of every project; the four canvas charts; the locales gain the `project.*` strings.
- Not changed: the backend, the solvers, the views and their modules, the plugins and the plugin contract.

## Result

- Two projects open different models side by side, each runs on its own, and after a reload both panes and both models come back.
- A project saved to a file opens again as a new tab with the same model; closing a project removes its keys.
- The unit tests, 31, and the end-to-end specs, 23, pass, the existing ones unchanged.

## Open items

- A project offers its views and plugins on its view rail one at a time; choosing which pages a project shows, and two of them side by side, follows.
- A comparison page that overlays results of one project or of several projects follows.
- Plugins are not yet grouped, and the model tree is still the way to choose a model.
- A tab cannot yet be moved out of the browser window.
