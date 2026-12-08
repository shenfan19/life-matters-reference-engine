# Writing a Bundle Plugin

A bundle plugin is a plugin whose interface is a small web app. The GUI shows it as a full-page view, next to Overview, Simulation and Optimization, and it can talk to the backend and to the GUI. This guide is all you need to write one. The older kind of plugin, a `run(inputs)` backend with no page, is described in [INTERFACE.md](INTERFACE.md).

A small template to copy is in [`docs/plugin_template/`](../docs/plugin_template/), and three complete plugins are in this folder: [`ve_graph/`](ve_graph/) draws a graph from the selected model, [`model_compose/`](model_compose/) works on several ticked models, and [`body_map/`](body_map/) places the ticked models on the organs of a paper-doll body. Each of them has a `docs/` folder.

---

## 1. Folder layout

```
plugins/
└── my_plugin/
    ├── manifest.yaml
    ├── backend.py        # optional, only if the page needs the backend
    └── dist/             # the static files of the page
        ├── index.html
        └── ...           # scripts, styles, images
```

The backend finds a plugin by looking for `manifest.yaml` in `plugins/`, up to two folders deep, so a category folder such as `plugins/visualizers/` is fine. Restart the backend after adding a plugin.

`dist/` is just a folder of static files. It can be written by hand, as in the template, or built by any tool, for example Vite. Whatever you use, make asset paths relative, such as `sample.svg` or `./assets/app.js`, because the page is served under `/api/plugins/{id}/bundle/`.

---

## 2. `manifest.yaml`

```yaml
id: my_plugin                   # unique, snake_case
name: My Plugin
version: '0.1.0'                  # the plugin's own version, independent of the engine's
contract_version: 2             # the contract described here
description: One sentence about what it does.
author: Your Name

backend:                        # optional
  entry: backend.py
  class: MyPlugin

ui:
  type: bundle
  root: dist                    # folder of static files, relative to the plugin folder
  entry: index.html             # opened first, relative to root
  title: My Plugin              # label and tooltip of the strip button; default is name
  icon: TableOutlined           # see the list below; default is AppstoreOutlined
  order: 40                     # position in the strip, small first; default is 1000
  group: analysis               # the group the page is listed under; default is other
  model_selection: single       # 'multi' turns the model library into checkboxes, see section 4
```

Icons you can name in `ui.icon`: `ApartmentOutlined`, `AppstoreOutlined`, `BarChartOutlined`, `BoxPlotOutlined`, `ClusterOutlined`, `DotChartOutlined`, `FileTextOutlined`, `PictureOutlined`, `TableOutlined`, `UserOutlined`. Any other name falls back to `AppstoreOutlined`.

Groups you can name in `ui.group`: `model` for pages that find, show or put models together, `analysis` for pages that analyse runs and results, `export` for pages that hand a model or its results to something outside the engine. Any other name makes a group of its own, listed after these under that name, and a plugin without `ui.group` is listed under Other.

Plugins with `ui.type: none` or `component` are not shown in the strip.

---

## 3. How the GUI shows a bundle plugin

- A vertical strip sits at the left of a project. It holds one button for each page the project added. A new project has the model library and Overview.
- The plus at the foot of the strip opens the plugin library. It lists every page under its group, Basic for the built-in views and then the groups of `ui.group`, each plugin by its `ui.title` and its manifest `description`, in the order of `ui.order`, with a button that adds it to the end of the strip. A right-click on a button removes it. A plugin that a link or another plugin opens is added by itself.
- Clicking a plugin button covers the main page with the plugin page in an iframe. The model library, a page of its own that a project shows beside the main page by default, stays where it is and keeps its selection. Clicking one of the built-in buttons goes back.
- A right-click on a button opens that page beside the main one. Both pages work at once, and the line between them is dragged to share the width. The page beside has a bar with its title, a button that moves it to the other side, a button that swaps the two pages and a button that closes it. A plugin page beside the main one receives the same messages as on the main page.
- A button shows its icon and a label of up to two lines, so a short `ui.title` reads best. The full title is the tooltip.
- With no bundle plugin installed the strip shows only the built-in buttons.
- The page is loaded from `/api/plugins/{id}/bundle/?theme=dark|light&lang=zh-CN`. The query string means a page opened on its own still knows the theme and language.

---

## 4. Messages between the page and the GUI

Both directions use `window.postMessage`.

The page tells the GUI it can receive messages:

```js
parent.postMessage({ type: 'lm-ready' }, '*');
```

The GUI answers with the current context, and sends it again whenever the selected model, the theme or the language changes:

```js
window.addEventListener('message', (e) => {
  if (e.data && e.data.type === 'lm-init') {
    // e.data = {
    //   type: 'lm-init',
    //   model: { key, title, path } | null,   // the model selected in the tree
    //   theme: 'dark' | 'light',
    //   lang: 'en' | 'zh-CN' | 'zh-TW' | 'fr'
    // }
  }
});
```

`model.path` is the path of the model file relative to the models directory. Pass it to your backend to read the model, see section 6.

**Several models.** A plugin that sets `ui.model_selection: multi` also gets the field `models`, a list of `{key, title, path}`: the models the project has selected, in order, which are the members of its composition when there are two or more (ADR 0174), or the one model open. The model library shows a checkbox on every model while the plugin view is open; a plugin that needs this is best used with the library beside it. `model` holds the model open, which is the composition when there is one. Without `multi`, `models` is an empty list. `key` is what the file routes take, and `path` is what `load_model` takes. A plugin that sends `lm-set-models` selects those models in the project.

**Asking the host to select models.** A plugin with `model_selection: multi` can send `{ type: 'lm-set-models', paths: ['references/.../a', 'references/.../b'] }` to its parent. The host selects exactly those models, in that order, as the project's composition when there are two or more, and answers with a new `lm-init`. A path may be written with or without the `.yaml` suffix, and a path that is not in the tree is skipped. The message is ignored for a plugin that did not ask for multi selection.

**Filtering the tree and moving between plugins.** Any bundle page can send `{ type: 'lm-filter-models', paths: [...], label: 'Liver' }` to its parent. The model library then shows only those models, opens the folders that hold them, and shows a bar with the label and a button that clears the filter. `paths` is a list of model paths with or without the `.yaml` suffix, and `paths: null` clears the filter. The filter stays when the user changes to another view. A page can also send `{ type: 'lm-open-plugin', id: 'model_compose' }` to switch to another bundle plugin, and models ticked in the library stay ticked, so a page can find models, tick them and hand them to a plugin that works on them.

**Button order.** A user can drag the plugin buttons into a different order, which the project remembers. `ui.order` only sets the order for buttons the user has not moved.

**Two pages at once.** The model library shows checkboxes while a plugin with `model_selection: multi` is on either page, and both pages receive the ticked models if both asked for them. `lm-open-plugin` from either page opens the plugin on the main page.

Follow the theme: the GUI has a dark and a light mode and a plugin page should look right in both. The template switches a `data-theme` attribute on `<html>` and define their colors as CSS variables.

---

## 5. Backend endpoints

A page calls its own backend with a POST:

```js
const res = await fetch('/api/plugins/my_plugin/fields', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ inputs: { path: model.path } })
});
const data = await res.json();
```

The endpoint name in the URL, here `fields`, calls the method `endpoint_fields(self, inputs)` of the class named in the manifest. The method receives the `inputs` object and returns a dict.

```python
class MyPlugin:
    def __init__(self, context):
        self.ctx = context

    def endpoint_fields(self, inputs: dict) -> dict:
        model = self.ctx.load_model(inputs['path'])
        return {'success': True, 'variables': len(model['variables'])}
```

Rules:

- The endpoint name must match `^[a-z][a-z0-9_]*$`. Anything else, and any name with no `endpoint_<name>` method, returns 404.
- `run` is the old entry point and still calls `run(inputs)`.
- Only methods whose names start with `endpoint_` can be reached from outside. Helper methods are not exposed.
- An exception inside an endpoint returns 500 with the message. Return `{'success': False, 'error': '...'}` for errors the page should show.
- A new instance of the class is created on every call and `backend.py` is loaded again each time, so keep no state in the class. Use `self.ctx.set_cached` only within one request.

---

## 6. `PluginContext`

`self.ctx` gives a plugin:

| Method | Purpose |
|--------|---------|
| `load_model(path, validate=True)` | Loads a model by its path relative to the models directory, imports resolved, and returns the same structure as the `data` field of `GET /api/models/{name}`: `metadata`, `variables`, `equations`, `simulation`, `optimization`, `plans`, `imports`, `provenance`. Raises `ValueError` for an absolute path, a path containing `..`, or a model that cannot be found. With `validate=False` it also loads a component that reads variables another component defines, which fails validation alone, and it bypasses the model cache so the unvalidated model is never returned to a validated request. |
| `models_directory` | The absolute path of the models directory, read only. |
| `run_simulation(...)` | Runs a full simulation, for plugins that need a fresh run. |
| `log(message)` | Prints to the backend log. |
| `get_cached(key)`, `set_cached(key, value)` | A cache that lives for one request. |

Each variable in `load_model(...)['variables']` has `type` (`state`, `input` or `parameter`), `unit`, `description`, `value` and the evidence fields. Each equation has `dynamics`, a map from the variable it updates to its expression, plus `priority`, `condition` and `description`.

---

## 7. Safety notes

- Only the files under `ui.root` are served. A request that resolves outside it returns 400.
- A plugin page runs in the same origin as the GUI. Load only code you trust.
- A bundle plugin can read any model the backend can load. It cannot read outside the models directory through `load_model`.
- Do not load scripts from the internet. A plugin page should work offline, so put the files it needs inside `dist/`.

---

## 8. Checklist before you share a plugin

- It appears in `GET /api/plugins` and as a button in the strip after a backend restart.
- It looks right in dark and light mode.
- It shows something sensible when no model is selected, `model` is `null`.
- Switching to another model in the tree updates it.
- It makes no request to another site.
