# Model Compose plugin

Model Compose shows how the models selected together are joined. The user selects models in the model library, and the project opens them as a composition that imports them (ADR 0174 in the engine decisions folder); the plugin draws each selected model as a node. Models that share a variable are joined through that variable, shown as a circle, with an arrow from the model that writes the variable and an arrow to each model that reads it. A variable written by more than one model is flagged, because the composition updates it more than once per step.

## What to open

| Question | Open |
|----------|------|
| How do I use the page and what do the colors and arrows mean | [interface.md](interface.md), section 3 |
| What do the backend endpoints receive and return | [interface.md](interface.md), sections 1 and 2 |
| What the composition does with shared declarations and equations | [design.md](design.md), section 5 |
| How are the samples chosen and checked | [design.md](design.md), section 7 |
| Why is it built this way and what are its limits | [design.md](design.md) |
| How is a plugin like this written | [writing_a_plugin.md](../../ve_graph/docs/writing_a_plugin.md) |
| What changed in the host so that this plugin is possible | ADR 0158 in the engine decisions folder |

## Files

- manifest.yaml: identity, the strip button, and `model_selection: multi`.
- backend.py: the endpoints `compose` and `samples`.
- dist/index.html: the whole page, one file, no external library.
- docs: this folder.

## Tests

- Backend: the analysis is tested on three small models written for the test, one of which updates a variable that another also updates, and on the sample list against the public models repository.
- Page: exercised in a headless browser with the analysis endpoint answered by the real backend function. It covers the empty and single-model states, the graph and findings, dragging and removing a model.
- Whole path: the GUI with the real backend was driven through selecting models in the library, the graph following the ticks, and leaving the plugin view.
