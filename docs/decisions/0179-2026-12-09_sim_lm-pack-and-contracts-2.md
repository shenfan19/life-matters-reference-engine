# 0179 — LM Pack: Packs from LM Files, the Sim and Opt Contracts 2, and the lm Folder of a Game

**Date**: 2026-12-09
**Status**: ✅ implemented for Care for You; The Past Is Yet to Come and the life game still use the game bridge of ADR 0166

---

## Background

ADR 0178 writes every system, preset, person and rule of a game as an LM file. A system file holds imports, a step, outputs and conversion equations, and a person file imports a system and changes values. The concepts, bridge files and composition of the game bridge plugin are no longer needed to build what a game runs.

## Decision

**1. A new plugin, `plugins/lm_pack`, makes and installs packs.** A sim pack is a system file of the library with its imports merged by the loader of the engine. An opt pack is the optimization block of an LM file. The plugin holds the two runtimes, lm-sim and lm-opt, version 0.2.0.

**2. A game reads the names of the model.** The inputs of a sim pack are the variables of type `input`, and its outputs are `simulation.output_variables`. How a write is delivered, total or level, comes from the regimens of the file (ADR 0132), and an input no regimen names is delivered as a total. Conversion to the levels of a game is written in the system as equations. There is no vocabulary of concepts.

**3. Sim contract 2.** Init, step, outputs, snapshot and restore carry `v: 2`. Writes are `{var, value, source}`. A total adds to what the plan gives the same input in the step. Among several levels, the source of highest priority wins: player, opt, event, plan. Outputs carry the time of the subject in minutes. Subjects can be added and removed without clearing the others. A snapshot restores into any pack of the same signature, the hash of the names, units and deliveries of the inputs and outputs.

**4. Opt contract 2.** Candidates are lists of writes to inputs. The rollout decider takes its objectives, constraints, decision grid and horizon from the optimization block, with the metrics `final`, `max`, `min` and `mean`, constraints with or without a metric, and objectives compared in order. The kind `random` becomes `weighted`. Scores are objective vectors, `null` when a constraint is broken.

**5. People are compiled into the sim pack.** `people.json` holds, for every person file named in `deploy.yaml`, the values that differ from the system and its seed. A person file that declares variables or changes equations is refused.

**6. The lm folder of a game.** A game keeps `lm/` with `deploy.yaml` written by hand. `deploy` writes `slots.json`, `packs/` and `runtime/sim` and `runtime/opt` with stamps. It installs only when every pack passes its checks, removes packs no slot names, and refuses to overwrite an edited runtime copy.

**7. Checks.** The sim pack runs a day on lm-sim without warnings. Every variable agrees with the engine within a relative 1e-6, for the system and for each person. The opt pack decides on its grid and leaves the body unchanged. A pack is `draft` when every check passes, `failed` otherwise.

## Scope of impact

- New: `plugins/lm_pack/` with `lm_pack.py`, `backend.py`, `manifest.yaml`, `runtime/sim`, `runtime/opt`, `tools/pack_check.mjs`, `tests/test_lm_pack.py`, `tests/conformance.mjs`, `README_lm_pack.md`.
- Model library: `models/games/care/` with `care_body`, `cond_diabetes` and `people/paternal_grandpa`; LM format 1.1 section 14 places the main model, people and rules of a game under `models/games/<game>/`.
- Care for You: `frontend/lm/` replaces `frontend/packs/` and `src/opt/lm_opt/`. The pack backend and the opt host speak contract 2, and a `diet` slot scores the dinner choices.
- The game bridge plugin and its runtimes 0.1.0 stay for the games that still use them, and for the integrator of Care for You that converts its own model files.
