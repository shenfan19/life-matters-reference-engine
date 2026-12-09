# 0175 — The Model Editor Shows the Selection, and the Picker Keeps Compositions

**Date**: 2026-12-08
**Status**: ✅ implemented, part of 2.1

---

## Background

The model editor of [ADR 0172](0172-2026-12-08_sim_model-library-page-favorites-and-model-picker.md) worked on files ticked in the model library while it was open, a list of its own apart from the selection of the project. Opening it put the library beside it and locked every other page until its cross closed it. Since [ADR 0174](0174-2026-12-08_sim_composition-of-selected-models.md) a project has one selection, a model or a composition of models, shared by the library, the pages and the plugins. The model picker listed the models the project had a session for: a composition was not listed, and a model opened without being edited was listed only after its session was written.

## Decision

**1. The model editor is a page like the others.** It shows the models the project has selected: one card for a model, one card for each member of a composition. It has no list of its own, the library has no checkboxes for it, and it locks no page; the page beside it is whatever the project keeps beside. The model toolbar is the one of Overview, Simulation and Optimization, with the model picker and, for a composition, the composition bar; on its right the editor creates a model file, uploads one into the session, and splits the one file selected into its parts.

**2. What the editor changes reaches the selection.** A file saved is read again, so every page shows it as it now is. Closing the card of a member takes it out of the composition; a single model has no close button, because it is what the project has open. A file deleted leaves the selection: a composition keeps its other members, a model leaves nothing selected, and a model of the session is removed from the session. A model created or uploaded in the editor becomes the selection and opens in edit mode.

**3. The library composes in the editor.** With two models or more selected, the header of the library shows a button Compose with their number. It opens the model editor on them, where the composition bar saves them as a scenario file that imports them, or downloads it on the online demo. The button of the bar follows the members it would import, before the sources of the three blocks. The edit button of the library opens the editor on the selection as it is.

**4. The project keeps a history.** Each model or composition the project opens is put first in `history`, kept in `sim_persist`: the members in order and, for a composition, the sources it was last used with. An entry for the same model or the same set of members is replaced, and twenty are kept. A project of 2.0 starts its history from the models and compositions it has a session for. The model picker lists the favorites, then the history; a composition is listed by the titles of its members, opens with its order and sources, and is left out once one of its members is no longer in the library. Each entry of the history has a cross that takes it out.

**5. A selection made one model at a time is one entry.** Ctrl, Shift and the checkboxes add models one by one, and each step opens the composition it gives, so that the pages follow the selection without a button to confirm it. In the history each such step replaces the entry of the step before, the model the selection started from included: clicking A and then B and C with Ctrl leaves A + B + C alone, not A and A + B. The selection is used once a setting is edited, a run started or the member a block comes from chosen on it; looking at it on another page does not use it. The next step after that leaves it and makes an entry of its own. An entry that was in the history before the selection began, opened from the picker for example, is never replaced. A plain click, the picker, a plugin and the composition bar always start a new selection. The chain is `PickChain` in `core/composition.ts`, held by the core and moved on by `useComposition`.

## Scope of impact

- Changed: `CompositionBar.tsx` puts its save button after the members; `views/BuilderView.tsx` shows the selection under the model toolbar with the tools of the editor; `FileEditor.tsx` tells when a file is saved or deleted and draws the close button only where closing gives the file up; `useBuilderState.ts` drops `builderCheckedFiles`, `builderSessionMetas`, `openBuilder`, `closeBuilder` and the toggles, and makes a new or uploaded model the selection; `useCore.ts` drops `builderOpen` and the lock of the tabs and keeps `history`; `useCorePersistedUI.ts` and `readSP` keep `history` and accept `builder` as the main page; `Simulator/index.tsx` no longer puts the library beside the editor nor pauses the address while it is open; `ViewRail.tsx` drops the locked buttons and the cross of the editor; `SimModelTree.tsx` drops the editor's checkboxes and tools and shows the Compose button; `ModelPicker.tsx` lists the history; `useComposition.ts` opens a composition with given sources; `core/composition.ts` gains `Recent`, `withRecent`, `membersOfKey` and `PickChain`; the locales gain `sim.tree.compose`, `sim.tree.compose_tip`, `sim.picker.composition` and `sim.picker.forget`, and drop `sim.builder.close_edit` and `sim.builder.tab_locked`; the rail spec.
- New: `gui/e2e/specs/regression-editor.spec.ts`.
- Not changed: the backend, the cards of the editor and what they edit, the composition bar.

## Result

- The editor opened on a model shows its card; Ctrl with a click on a second model and Compose show both cards under the composition bar; the picker opens the model alone and then the composition with the source it had.
- A model and then two more with Ctrl leave one entry in the history; after a source is chosen, taking a member out with Ctrl makes a second; a composition opened from the history and grown with Ctrl keeps its entry; the cross takes an entry out, and it stays out after a reload.
- The unit tests, 44, and the end-to-end specs, 32, pass.
