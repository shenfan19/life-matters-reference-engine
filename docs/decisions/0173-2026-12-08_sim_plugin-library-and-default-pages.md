# 0173 — The Plugin Library: a Project Starts with Two Pages and Adds the Others

**Date**: 2026-12-08
**Status**: ✅ implemented, fourth part of 2.0

---

## Background

A project of [ADR 0170](0170-2026-12-08_sim_pages-of-a-project-side-by-side-and-plugin-groups.md) showed every view and every bundle plugin on its rail and kept the order of the buttons and the buttons it hid. Each plugin installed later appeared on the rail of every project. With the model library a page of its own ([ADR 0172](0172-2026-12-08_sim_model-library-page-favorites-and-model-picker.md)), the rail of a new project held five views and six plugins before anything was chosen.

## Decision

**1. A project lists the pages on its rail.** The rail shows the pages of `railPages`, in that order, kept in `sim_persist`. The interface calls every page a plugin, the views that ship with the engine as well as the bundle plugins. A new project has `DEFAULT_RAIL_PAGES`, the model library and the overview (`views/registry.tsx`). `railOrder` and `railHidden` are no longer read, and the 1.x keys `lm_rail_order` and `lm_rail_hidden` are removed on load, so every project starts again with the default pages.

**2. The plugin library adds a page.** A plus at the foot of the rail opens the plugin library. It lists every page under its group, as the pages menu did, with its icon, its title and one line on what it does: the `descKey` of a view, the `description` of a plugin manifest. A page not on the rail has a button that adds it to the end of the rail; a page already there is marked as added.

**3. A right-click on a button removes it.** The menu of a button opens the page beside the main one, closes the page beside, or removes the button. Removing the page beside closes it. Removing the main page shows the next page on the rail that is not beside. The last page on the rail cannot be removed, and while the model editor is open neither the editor nor the model library can. The model library is removed like any other page, since other plugins such as Body Map also lead to models.

**4. A page that is open is on the rail.** A deep link, the edit button of the model library that opens the model editor, or a plugin that opens another one can show a page the project had not added; its button is added at the end of the rail.

**5. The menu of the empty rail** opens the plugin library or restores the default pages.

## Scope of impact

- Changed: `ViewRail.tsx` draws the pages of the project, the plus and the plugin library, and the menu of a button removes it; `Simulator/index.tsx` removes a page and adds a page that is open; `useCore.ts`, `useCorePersistedUI.ts` and `readSP` keep `railPages` and drop `railOrder` and `railHidden`; `projectStore.ts` removes the 1.x rail keys; `registry.tsx` has `DEFAULT_RAIL_PAGES`; `ViewDef` gains `descKey` and the five views name theirs; `usePlugins.ts` reads the manifest `description`; the locales gain `sim.rail.library`, `sim.rail.add`, `sim.rail.added`, `sim.rail.remove` and `sim.page_desc.*`, and drop `sim.rail.pages`, `sim.rail.hide` and `sim.rail.menu_title`; the end-to-end helper `addPage` and the specs that used the rail.
- Not changed: the backend, the plugins and their manifests, the page beside and its side.

## Result

- A new project shows Models and Overview; Simulation, Optimization, the editor and the plugins are added from the library, removed from the rail, and the choice stays with the project after a reload.
- The unit tests, 32, and the end-to-end specs, 27, pass.

## Open items

- The plugin library lists what is installed; adding a plugin to the engine is still a folder under `plugins/`.
