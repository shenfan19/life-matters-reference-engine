# 0172 — The Model Library Is a Page, with Favorites and a Model Picker

**Date**: 2026-12-08
**Status**: ✅ implemented, third part of 2.0

---

## Background

Each project of [ADR 0169](0169-2026-12-08_sim_projects-as-tabs-and-split-panes.md) had a model tree in a fixed panel at its left, with a button on the view rail that collapsed it. The tree was the only way to choose a model, the place where the model editor ticked its files, and the place where a plugin that asked for several models had them ticked. Every page of [ADR 0170](0170-2026-12-08_sim_pages-of-a-project-side-by-side-and-plugin-groups.md) shared the width that the panel left.

## Decision

**1. The model library is a page.** The tree, its list mode and search, the models imported in the session, the tools of the model editor and the filter a plugin sets are the page Models, `views/LibraryView.tsx`, first on the rail and in the group Basic. It is shown on either page of the project like any other, so it can be beside the main page, take the whole width, or be hidden from the rail. The fixed panel and the button that collapsed it are gone. The shell of the project holds what the page shows, because that depends on the other pages, and hands it over in `ModelLibraryContext`.

**2. A project starts with the library beside the main page, on the left.** The page beside has a side, `sideAt`, `left` or `right`, kept in `sim_persist`, and a button on its bar moves it to the other side. A project that had never chosen a page beside, a new project or one from 1.x, started with Models beside the main page on the left at a fifth of the width, where the tree was. [ADR 0173](0173-2026-12-08_sim_plugin-library-and-default-pages.md), point 6, replaced this: a project starts with one page.

**3. The model editor has the library beside it.** While the editor is open the page beside it is Models, whatever the project keeps beside, because the editor works on the files ticked there; the page kept beside comes back when the editor closes. The editor button is labelled Model Editor, so that it is not confused with the page Models. [ADR 0175](0175-2026-12-08_sim_model-editor-on-the-selection-and-history.md), point 1, replaced this: the editor shows the models selected and is a page like the others.

**4. A star marks a favorite.** Every model of the library has a star, shown on hover and filled for a favorite. The favorites are listed at the top of the library, ticked there like any model while the editor or a plugin that asked for several models is open. They are one list for the browser, shared by every project, kept under `lm_favorite_models`. Like the language they are a choice of the user and are never set aside after a load that did not settle. There are no other collections.

**5. The model picker.** The model toolbar of Overview, Simulation and Optimization starts with the model of the project. A click opens a list of the favorites and of the models the project opened before, since [ADR 0175](0175-2026-12-08_sim_model-editor-on-the-selection-and-history.md) its history with the compositions; typing searches every model by title or path. Choosing a model opens it as a click in the library does.

**6. Every model is listed the same way.** A model that imports others is listed in its folder like any model and opened in the same way. The library does not set models apart as systems.

**7. Tests wait on the workbench.** The workbench carries `data-library`, the number of top folders of the library, so a test knows the library has loaded whether or not the page Models is on screen.

## Scope of impact

- New: `gui/src/components/views/LibraryView.tsx`, `gui/src/components/Simulator/libraryContext.ts`, `gui/src/components/sim_tab/ModelPicker.tsx`, `gui/src/core/favorites.ts`, `gui/e2e/specs/regression-library.spec.ts`.
- Changed: `Simulator/index.tsx` draws no fixed panel, puts the library beside the editor and draws the page beside on its side; `useCore.ts` drops the panel width and collapse and keeps `sideAt`; `readSP` checks `sideAt`; `SimModelTree.tsx` fills its page and shows stars and favorites; `GlobalModelToolbar.tsx` and `toolbars.tsx` show the picker; `ViewRail.tsx` drops the collapse button; `CenterTab` gains `library`; `Workbench.tsx` carries `data-library`; `useResize` is removed; the locales gain `sim.tab.library`, `sim.tree.favorite*`, `sim.picker.*`, `sim.rail.to_left`, `sim.rail.to_right`, rename the editor button and drop `sim.builder.expand_lib` and `sim.builder.collapse_lib`; the end-to-end helper `waitForTree` and the rail, pages and feedback specs.
- Not changed: the backend, the plugins and the messages between the host and a plugin; a plugin that asked for several models has them ticked in the library page.

## Result

- A new project shows Models on the left of Overview; the page moves to the right, swaps with the main page or closes like any page beside.
- A starred model is listed under the favorites in the library and in the picker of every project, and stays after a reload.
- The unit tests, 33, and the end-to-end specs, 27, pass.

## Open items

- The merge of the model editor and the merge of the plugin Compose do the same; the editor keeps its own until a plugin can hand a merged model to the project as a session model.
