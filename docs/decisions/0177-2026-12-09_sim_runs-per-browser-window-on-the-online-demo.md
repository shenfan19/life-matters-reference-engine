# 0177 — The Runs of One Browser Window on the Online Demo

**Date**: 2026-12-09
**Status**: ✅ implemented, part of 2.1

---

## Background

[ADR 0129](0129-2026-07-10_sim_concurrency-limits-opt-jobs-and-sim-sessions.md) caps the optimizations and the simulation sessions running at once on the server, for all clients together, at 2 and 5 by default. On the online demo the interface of 1.x let a user run one job at a time: while one model ran, the run buttons of the others were off. Since [ADR 0169](0169-2026-12-08_sim_projects-as-tabs-and-split-panes.md) a browser window holds several projects, and each project kept that rule only for itself, so one window could start a job in every project and take the whole of the global caps.

## Decision

**1. A project runs one job at a time.** Starting a simulation stops its optimization and the other way round, as before; while one model of the project runs, the run buttons of its other models are off.

**2. A window runs at most two jobs at once, of which one optimization.** On the online demo, SCS mode, the projects of one browser window together have at most `LM_MAX_JOBS_PER_BROWSER` jobs running, default 2, and at most `LM_MAX_OPTS_PER_BROWSER` of them optimizations, default 1. Two runs let a user compare two projects side by side; one optimization, the heavier job, leaves the second of the two global optimization slots to another user. A run that would go past a limit cannot start: the run button of its project is off, and its tip names the runs of the other projects that hold the limit. The run of the project itself does not count, because a new run of the project replaces it. A paused simulation does not count, since it uses no processor time; its session still counts toward the global cap of ADR 0129.

**3. The server gives the limits.** `GET /api/config` answers `browser_jobs`, `{ total, optimization }`, read from the two variables in `paths.py`. The interface keeps no number of its own and limits nothing where the server is not in SCS mode. Each project writes its running job to a list of the window, `core/runningJobs.ts`, when it starts, and takes it out when it completes, pauses, fails or is closed.

**4. The global caps stay the guard.** The limit of a window is kept by the interface; a second window or a client of the API is held only by the global caps of ADR 0129, which are unchanged.

## Scope of impact

- New: `gui/src/core/runningJobs.ts` and its test, `test_verification/test_browser_job_limits.py`.
- Changed: `reference_engine/src/paths.py` and `app_state.py` read `LM_MAX_JOBS_PER_BROWSER` and `LM_MAX_OPTS_PER_BROWSER`; `routes/files.py` adds `browser_jobs` to `/api/config`; `useCore.ts` reads the limits, writes the job of the project and gives the run bars the reason a run cannot start; the simulation and optimization modules say which kind of job they run; `toolbars.tsx` turns the run buttons off; the locales gain `common.list_sep`, `sim.msg.window_job_limit` and `sim.msg.window_opt_limit`; `.env.example` and `scripts/scs_setup.sh` list the two variables.
- Not changed: the global caps, the simulation and optimization engines.

## Result

- The unit tests of the limits, five cases, and the test of `/api/config` pass.
