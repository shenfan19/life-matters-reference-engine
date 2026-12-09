// runningJobs.ts — the runs going in this browser window, one entry per project (ADR 0177).
//
// A project runs one job at a time, a simulation or an optimization. On the online demo (SCS mode) a window with
// several projects open is held to the limits the server gives in /api/config: so many jobs at once, of which so many
// optimizations. Each project writes its job here when it starts and takes it out when it stops, pauses, fails or is
// closed; the other projects read the list to keep their run buttons off while the window is at its limit.

import { useSyncExternalStore } from 'react';

export type JobKind = 'simulation' | 'optimization';

export interface RunningJob {
  projectId: string;
  kind: JobKind;
  // what the run is on, for the tip of a button that is off
  title: string;
}

// what the server allows one window, null until /api/config has answered or where nothing is limited
export interface JobLimits {
  total: number;
  optimization: number;
}

let jobs: RunningJob[] = [];
const listeners = new Set<() => void>();
const emit = () => listeners.forEach(l => l());

export function setProjectJob(projectId: string, job: Omit<RunningJob, 'projectId'> | null) {
  const rest = jobs.filter(j => j.projectId !== projectId);
  jobs = job ? [...rest, { projectId, ...job }] : rest;
  emit();
}

export function useRunningJobs(): RunningJob[] {
  return useSyncExternalStore(
    l => { listeners.add(l); return () => { listeners.delete(l); }; },
    () => jobs,
  );
}

// Why a project may not start a job of this kind now, as the jobs of the other projects that hold the limit; empty
// when it may. The project's own job does not count, because starting another one stops it.
export function blockingJobs(all: RunningJob[], projectId: string, kind: JobKind, limits: JobLimits | null): RunningJob[] {
  if (!limits) return [];
  const others = all.filter(j => j.projectId !== projectId);
  if (others.length >= limits.total) return others;
  if (kind === 'optimization') {
    const opts = others.filter(j => j.kind === 'optimization');
    if (opts.length >= limits.optimization) return opts;
  }
  return [];
}
