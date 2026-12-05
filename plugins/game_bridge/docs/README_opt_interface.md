# Opt interface

The opt interface is the contract between an adapter and a decider. A decider answers one question, what to do next, from what it is shown. It never changes a body: bodies belong to the cores of the sim contract in [README_core_interface.md](README_core_interface.md), and the adapter in the middle merges what a decider chose with the other sources of writes before a core steps.

The two contracts are kept apart so that a game that makes no decisions loads only the sim runtime, and so that either side can be replaced without touching the other. The runtime has one package for each, copied separately by `tools/vendor.py`:

| Package | Folder | Contract |
|---------|--------|----------|
| lm-sim | `runtime/sim` | sim contract, the cores |
| lm-opt | `runtime/opt` | opt contract, the deciders |

The contract is version 1. The messages are JSON.

## What to open

| Question | Open |
|----------|------|
| Which messages exist | Section 1 |
| Which deciders ship, and what opt.json holds for each | Section 2 |
| How a decider looks ahead without touching the body | Section 3 |
| Where randomness comes from | Section 4 |
| How the adapter, the cores and the deciders are connected | Section 5 |

## 1. Messages

| Message | Direction | Content |
|---------|-----------|---------|
| hello | decider to adapter | Name, kind, the concepts and game features it reads, the handles and actions it may return, whether it needs the forecast port, whether it is deterministic, whether it can snapshot |
| decide | adapter to decider | Time in minutes, seed, the subjects with their readouts, features and candidates, and optionally a world |
| choices | decider to adapter | For every subject the chosen candidate, its handles and actions, the score of every candidate; optionally a world; warnings |
| snapshot, restore | both | The state of a decider that keeps one. A stateless decider says `snapshot: false` in hello |

```json
{ "v": 1, "kind": "decide", "t": 480, "seed": 17, "subjects": [
  { "id": "p1", "readouts": { "glycemic_level": 0.41 },
    "candidates": [ { "id": "rest", "handles": [ { "concept": "activity_load", "mode": "level", "value": 0 } ] },
                    { "id": "walk", "handles": [ { "concept": "activity_load", "mode": "level", "value": 0.3 } ] } ] } ] }
```

```json
{ "v": 1, "kind": "choices", "subjects": [
  { "id": "p1", "choice": "walk", "handles": [ { "concept": "activity_load", "mode": "level", "value": 0.3 } ], "actions": [],
    "scores": { "rest": 0.44, "walk": 0.38 } } ], "warnings": [] }
```

A choice that is one per subject goes in `subjects`. A choice that divides something among subjects, such as who looks after whom, is made from the whole picture at once: the adapter sends it as `world`, any JSON the rule reads, and the rule answers with a `world` of its own. The adapter checks every choice before it acts on it, as it checks every readout of a core.

## 2. Deciders

`makeOpt(spec, ports)` builds a decider from the content of opt.json.

| Kind | What it does | opt.json |
|------|--------------|----------|
| rule | Calls a function the host supplies with the message and the parameters | `rule`, the name the host registered; `params` |
| random | Draws a candidate by weight | candidates may carry `weight`, default 1 |
| rollout | Tries every candidate over a horizon through the forecast port and takes the cheapest feasible one | `objective`, readout weights summed, smaller is better; `constraints`, a `min` or `max` per readout; `horizon_minutes`; `max_evaluations` |
| table | Reads the choice off a table made offline | `bins`, a list of `[readout, edges]`; `table`, the bin key such as `0,2` to a candidate id; `default` |

A rule is the decider of a game: its parameters can be tuned offline by the optimizer of the engine and shipped as an opt pack of kind rule, which replaces the parameters of the same name and keeps the others. A table is how an optimization too slow for play reaches a game: the engine solves it offline for every bin of the readouts.

An opt pack is made from an opt file in `library/opt` with `backend.py pack`, see section 12 of [README_game_bridge.md](README_game_bridge.md). Its pack.json names the decider kind, what it reads and returns, and `for_sim`, the sim pack it was made for.

## 3. The forecast port

A rollout decider has to look ahead. It does not hold a core: the adapter gives it a forecast port, a function `forecast(subject, handles, minutes)` that returns the readouts at the end of the horizon. `forecastFromCore(core)` makes the port from any core of the sim contract that can snapshot: it steps the subject with the given handles, reads the readouts, and restores the snapshot, so the body is where it was. The decider knows the sim contract only, never a particular core, which keeps the two packages independent. A remote core behind the same contract serves as well.

The cost of a rollout is the number of candidates times the steps of the horizon, which is why opt.json caps the candidates with `max_evaluations`.

## 4. Randomness

No decider draws from `Math.random`. A random decider draws from the seed of the message, the time and the subject, so the same message gives the same choice and a replay of a game gives the same decisions. A game that rolls its own numbers puts them in the features or the world of the message.

## 5. How the parts are connected

The adapter of the game sits in the middle. Cores and deciders speak only to the adapter, through their contracts, and never to each other; the forecast port is the one path from a decider to a core, and it goes through the adapter. In every step the adapter builds the picture from the game and the readouts, asks the decider, merges the writes of the player, the events, the decider and the presets by priority, steps the core and turns the readouts back into the game's terms. A game that makes no decisions leaves the decider out and the rest is unchanged.

## 6. Conformance

`tests/conformance/run_opt.mjs` checks that a random decider repeats itself for the same message and follows the weights, that a table decider reads its bins, that a rollout decider on a real core picks the cheapest candidate and leaves the core as it was, that a rule decider passes the world through, and that a message of another contract version or an unknown kind is refused.
