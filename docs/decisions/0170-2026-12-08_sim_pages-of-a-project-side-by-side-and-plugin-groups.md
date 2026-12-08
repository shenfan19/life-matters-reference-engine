# 0170 — The Pages of a Project: Chosen per Project, Two Side by Side, Plugins in Groups

**Date**: 2026-12-08
**Status**: ✅ implemented, second part of 2.0

---

## Background

A project of [ADR 0169](0169-2026-12-08_sim_projects-as-tabs-and-split-panes.md) shows one page at a time: a view, Overview, Simulation, Optimization or the model editor, or a bundle plugin. The view rail kept the order of its buttons and the buttons hidden from it once for the whole browser, under `lm_rail_order` and `lm_rail_hidden`, so every project showed the same pages. The right-click menu of the rail listed every page in one list.

## Decision

**1. A page is a view or a bundle plugin.** Both kinds are buttons on the view rail of a project, and either kind can be the main page or the page beside it.

**2. Each project chooses its pages.** The order of the rail and the buttons hidden from it belong to the project and are kept in its `sim_persist` as `railOrder` and `railHidden`. A new project shows every page in the default order. The first load moves `lm_rail_order` and `lm_rail_hidden` into the first project, unless that project has its own, and removes both keys.

**3. Pages are listed by group.** A button at the foot of the rail, and a right-click on the empty part of the rail, open a menu that lists every page under its group with a tick to show or hide it, and resets the order and the ticks. The built-in views are under Basic. A bundle plugin names its group in the new manifest field `ui.group`: `model` for pages that find, show or put models together, `analysis` for pages that analyse runs and results, `export` for pages that hand a model or its results to something outside the engine. A group of another name follows these under its name, and a plugin without `ui.group` is listed under Other. VE Graph, Body Map and Compose are in `model`, Uncertainty and Robust Pareto in `analysis`, Export in `export`.

**4. A second page opens beside the main one.** A right-click on a button opens a menu that opens that page beside the main one, closes the page beside when it is that page, or hides the button from the project. The page beside has a bar with its title, a button that swaps the two pages and a button that closes it, and the line between the two pages is dragged to share the width, between a fifth and four fifths. Clicking the button of the page beside makes it the main page and puts the main page beside. The model editor is never beside, and the page beside is not drawn while the editor is open. The page beside and its share are kept in `sim_persist` as `sidePage` and `sideShare`, so they come back after a reload and travel with a project file.

**5. Both pages work at once on the same project.** A view beside works on the core of the project as on the main page. A plugin beside gets the same messages as on the main page. The model tree shows checkboxes while a plugin that asked for several models is on either page, and each such plugin receives the ticked models. The address bar names the main page only, and carries the ticked models only for a plugin on the main page. A plugin page that asks to open another plugin opens it on the main page.

## Scope of impact

- Changed: `ViewRail.tsx` takes the order and the hidden buttons from the project and offers the pages menu, the groups and the menu of a button; `Simulator/index.tsx` draws the main page and the page beside; `useCore.ts` and `useCorePersistedUI.ts` hold and keep the pages of the project; `readSP` checks the new fields; `projectStore.ts` moves the 1.x rail keys; `usePlugins.ts` reads `ui.group`; the manifests of the six bundle plugins name their group; `plugins/README_bundle_plugins.md`; the locales gain the `sim.rail.*` strings of the menus and groups.
- New: `gui/e2e/specs/regression-pages.spec.ts`.
- Not changed: the backend, which passes the manifest on as it is; the views and their modules; the messages between the host and a plugin.

## Result

- Overview and Simulation, or a view and a plugin, are shown side by side in one project, swap, share the width, and come back after a reload.
- Two projects show different pages, and the pages menu lists Basic, Models, Analysis and Export.
- The unit tests, 33, and the end-to-end specs, 25, pass.

## Open items

- A page that overlays results of several plans of one project, or of several projects, follows.
- A tab cannot yet be moved out of the browser window.
- The model tree is still the way to choose a model.
