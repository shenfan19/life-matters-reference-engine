# 0166 — Packs as the One Way Out, Two Runtime Packages, and the Export Page

**Date**: 2026-12-04
**Status**: ✅ implemented

---

## Background

The game bridge plugin could compose a system and export it, but only from the command line, its manifest said `ui: none`, and the workbench showed nothing of it. What a game received was two loose JSON files with no record of where they came from, no check that the JavaScript core computes what the engine computes, and no way for the game to tell which version it held. Games copied them by hand, or built their own bridge description from their own files.

Decisions had no home either. A game that chooses what to do next, such as who in a household looks after whom, kept its rule inside the game, and the runtime held only the cores that step a body. A decider that looks ahead needs a core to try its candidates on, and putting that inside a core would tie every game that makes no decisions to code it never uses.

## Decision

**1. A pack is the one way LM leaves the engine.** A pack is a folder made from one system file, a sim pack, or one opt file, an opt pack. It holds the content, `pack.json` and a `README.md`. `pack.json` names the pack `<id>@<version>`, lists what it answers and takes, gives every handle its mode, variables, unit and reference value, names the runtime package and the contract and vocabulary versions it needs, the sha256 of every source, the checks it passed and a digest of its content that does not depend on when it was built. A game reads packs and nothing else of the library.

**2. A sim pack is checked before it is written.** It must compose, it must run on the JavaScript core for a day and thirty steps with every readout between 0 and 1, and every state variable must agree with the LM Reference Engine running the same flat model over the same span within a relative 1e-6. A failed check writes nothing. A pack whose engine comparison could not run is marked `draft`, otherwise `verified`. Acceptance scenarios of a system have a place in the list and are skipped until a system names one.

**3. A game reads one packs folder.** Pack folders side by side and `slots.json`, which names the pack of every slot. A slot is a role in the game, the body or a disease, so a game swaps a pack by its slot and keeps its code. Installing a pack copies it, points the slot, and removes a pack no slot names.

**4. The runtime is split into two packages copied separately.** `runtime/sim`, lm-sim, holds the cores of the sim contract, which is the core interface unchanged. `runtime/opt`, lm-opt, holds the deciders of the new opt contract: hello, decide, choices and an optional snapshot. Four kinds ship: rule, a function the host supplies with parameters from the pack; random, a draw by weight from the seed of the message; rollout, every candidate tried over a horizon through a forecast port the adapter gives, the cheapest feasible one taken; table, a choice read off a table made offline. No decider draws from `Math.random`. `vendor.py copy sim|opt` stamps each copy with its package, and a stamp written before the split counts as sim.

**5. The adapter of a game sits in the middle.** Cores and deciders speak only to the adapter and never to each other. The forecast port, made from any core that can snapshot, steps the subject, reads the readouts and restores the snapshot; the decider depends on the sim contract and not on a core, so the two packages stay independent. A game that makes no decisions copies only the sim package.

**6. Targets and the export page.** A target is a game seen from the engine: its packs folder, its slots and their sources, where the runtimes go and a step to run in the game after an install. Targets live in `output/packs/targets.yaml`, outside the repository, because they hold local paths; the first time, the plugin writes one for each game it finds next to the repository. The plugin gains a page, Export, with a list to pick the target, the slots and the state of the runtime copies, the systems and deciders, the description of the selected one, a trial run on the JavaScript core with handles written by hand, Make pack, Install to target, the record of installs, and download and upload of packs as zip files. An upload whose content does not match its digest is refused. In SCS mode every write is refused and a download is made in a temporary folder.

**7. A system file and an opt file carry a version and a purpose.** The version is raised when the content changes, and it is the version of the pack.

## Alternatives considered

- Keep the loose JSON export and add a version number: it would still give no way to know the JavaScript core agrees with the engine, nor where a model came from.
- Put decide into the core interface: every game would carry deciders it does not use, and a core that decides could change a body where the adapter cannot see it.
- Let a decider call a core directly: the decider would depend on one core, and a replay or a player taking over would not line up with what the adapter merged.
- A canvas to draw wires between models: models are joined by concept and by shared names, so the wires follow from the selection; a drawing tool would add a second way to say the same thing.
- Targets in the repository: they hold paths of one machine.

## Scope of impact

- New: `plugins/game_bridge/pack.py`, `runtime/opt/`, `tools/pack_check.mjs`, `dist/index.html`, `library/opt/glycemic_activity.opt.yaml`, `docs/README_opt_interface.md`, `tests/test_pack.py`, `tests/conformance/run_opt.mjs`.
- Moved: the files of `runtime/` to `runtime/sim/`, with every import of the plugin's tools and tests.
- Changed: `backend.py` with the endpoints describe, trial, pack, packs, targets, save_target, install, download and upload and the commands pack and install; `tools/vendor.py` with the package argument; `manifest.yaml` with the page; the two shipped systems with `version` and `purpose`; `README_game_bridge.md` section 8.6, section 9 and a new section 12; `README_core_interface.md` section 8; `tests/test_vendor.py` and `tests/run_all.py`.
- Not changed: the engine, the solvers, the plugin framework, the vocabulary, the composition and the older exports lm, lmcore, care and tp.

## Result

- Both shipped systems make verified packs: the diabetes system compares 9 state variables with the engine over a day, the system of a stay in a hard place 174 over thirty days, both within a relative 1e-6.
- Every test group of the plugin passes, the new pack and opt groups included.

## Open items

- No system names acceptance scenarios yet, so the anchors check is always skipped.
- The vocabulary gives no unit for most handles; a pack gives the unit of the variable behind each handle, and a game converts its own units with that and the reference value.
- An opt pack is checked for its form only; a rollout or table decider is not yet run against the sim pack named in `for_sim`.
- The record of installs grows without limit.
