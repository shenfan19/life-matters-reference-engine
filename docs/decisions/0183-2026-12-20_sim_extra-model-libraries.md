# 0183 — Extra Model Libraries Mounted beside the Primary One

**Date**: 2026-12-20
**Status**: ✅ implemented

---

## Background

The engine read one model library, the directory `LM_MODELS_PATH` names. Model files kept in another directory could be run only by an absolute path. Their imports of the library did not resolve, and the GUI did not list them.

## Decision

**1. Extra libraries.** `LM_MODELS_EXTRA` lists extra libraries as `name=path` entries separated by `;`. A relative path is taken from the project root. An entry without `name=` is mounted under the name of its folder. A name is letters, digits, `_` and `-`. The engine refuses to start when a name is given twice, when its directory does not exist, or when the primary library has a top-level folder of that name.

**2. One namespace.** The path `<name>/a/b` names the file `a/b` of the extra library `<name>`; every other path names a file of the primary library. The loader, the GUI file endpoints (tree, read, save, delete, move, new, diff, validate, search, folders), the optimizer export, the scenario converter, the CLI and `cli/batch.py --input-dir` resolve paths this way. A path that leaves the library it names is refused. The GUI lists an extra library as a top-level folder of the model tree.

**3. Imports.** A rooted import in a file of an extra library, written `a/b` or `/a/b`, is looked up first in that library and then in the primary library. A file of the primary library, or a file outside every library such as the `lm/` folder of a game, looks only in the primary library. It cannot name an extra library, so the primary library and the packs of games never depend on one. A model given as data, a composition the GUI builds (ADR 0174), may name members of extra libraries by their paths.

**4. What stays with the primary library.** Plugins (`lm_pack`, `game_bridge`, `care_export`, `body_map`, `history`), story folders, split output, uploaded temporary models and the CSV files of table equations (`models_csv/`, ADR 0178) use the primary library only.

**5. Settings of a machine.** `paths.py` reads `.env.local` before `.env`; `.env.local` is not tracked, so a machine's extra libraries stay out of the repository. `/api/health` lists the names of the extra libraries.

## Consequences

- A library of models kept elsewhere runs, imports the primary library and appears in the GUI without being copied into it.
- A model moves from an extra library into the primary one by moving its files. Its rooted imports of the primary library keep their paths.
- The CLI reads the primary library from `paths.py`, as the GUI backend does, in place of `<project root>/models`.
- `test_verification/test_extra_libraries.py` covers parsing, mounts, paths, the import order, the refusal of an import from the primary library into an extra one, and compositions.
