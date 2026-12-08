// useSession.ts — per-model localStorage session storage + refs, one store per project (projectStore.ts)
//
// Owns: readMS, writeMS, initModelSessions,
//       modelSessionsRef, sessionReadyRef
//
// Exposes: persistSession, clearSession, getSession

import { useRef, useState } from 'react';
import { readJsonObject } from '../../core/savedState';
import type { ModelSession } from '../../types';
import { PLAN_COLORS } from './simUtils';
import { msKey, spKey } from '../../core/projectStore';

const isObj = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);
const isPos = (v: unknown) => typeof v === 'number' && Number.isFinite(v) && v > 0;
const SESSION_STRINGS = ['activePlanId', 'simStartDate', 'simEndDate', 'stepUnit'] as const;

// A saved session as the restore code can use it, or null when it cannot be used. The fields the simulation
// restores without a fallback (plans, events, dates, step) must be there and well formed, else the model starts
// from its file as on a first visit. Optional fields of the wrong type are removed, so their file default applies.
export function normalizeSession(raw: unknown): ModelSession | null {
  if (!isObj(raw)) return null;
  const s: Record<string, any> = { ...raw };
  const events = (v: unknown) => (Array.isArray(v) ? v.filter(isObj) : null);
  s.inputEvents = events(s.inputEvents);
  if (!s.inputEvents) return null;
  if (!Array.isArray(s.plans)) return null;
  s.plans = s.plans.filter(isObj).map(p => ({ ...p, inputEvents: events(p.inputEvents) ?? [] }));
  if (!s.plans.length) return null;
  if (SESSION_STRINGS.some(k => typeof s[k] !== 'string')) return null;
  if (!isPos(s.stepValue)) return null;
  s.optInputEvents = events(s.optInputEvents) ?? [];
  s.objectives = Array.isArray(s.objectives) ? s.objectives.filter(isObj) : [];
  s.constraints = Array.isArray(s.constraints) ? s.constraints.filter(isObj) : [];
  if (typeof s.optAlgo !== 'string') s.optAlgo = 'NSGA-II';
  if (!isPos(s.optPop)) s.optPop = 50;
  if (!isPos(s.optGen)) s.optGen = 80;
  for (const k of ['optStepValue', 'simRuns', 'optMcRuns', 'optSeed', 'optTotalGen', 'optElapsed']) if (k in s && !isPos(s[k]) && s[k] !== 0) delete s[k];
  for (const k of ['mcSeed', 'optMcSeed']) if (k in s && s[k] !== null && typeof s[k] !== 'number') delete s[k];
  for (const k of ['optStepUnit', 'optMethod', 'regroupXKey', 'regroupYKey', 'regroupGroupKey']) if (k in s && typeof s[k] !== 'string') delete s[k];
  for (const k of ['optHistory', 'optLogs']) if (k in s && !Array.isArray(s[k])) delete s[k];
  if (s.optResult != null && !isObj(s.optResult)) s.optResult = null;
  return s as ModelSession;
}

export const readMS = (pid: string): Record<string, ModelSession> => {
  let all: unknown;
  try { all = JSON.parse(localStorage.getItem(msKey(pid)) || '{}'); } catch { return {}; }
  if (!isObj(all)) return {};
  const out: Record<string, ModelSession> = {};
  for (const [key, raw] of Object.entries(all)) {
    const s = normalizeSession(raw);
    if (s) out[key] = s;
  }
  return out;
};

export const writeMS = (pid: string, sessions: Record<string, ModelSession>): void => {
  try { localStorage.setItem(msKey(pid), JSON.stringify(sessions)); } catch {}
};

// Initialize session map from localStorage; migrate legacy global inputEvents on first run.
export function initModelSessions(pid: string): Record<string, ModelSession> {
  const sessions = readMS(pid);

  // Migrate legacy sim_persist → per-model session
  try {
    const sp = readJsonObject(spKey(pid));
    if (typeof sp?.selectedKey === 'string' && Array.isArray(sp.inputEvents) && sp.inputEvents.length && !sessions[sp.selectedKey]) {
      sessions[sp.selectedKey] = {
        inputEvents: sp.inputEvents,
        optInputEvents: [],
        plans: [{ id: 'plan-1', label: '方案 1', color: PLAN_COLORS[0], inputEvents: sp.inputEvents }],
        activePlanId: 'plan-1',
        simStartDate: sp.simStartDate || '2026-01-01',
        simEndDate: sp.simEndDate || '2026-12-31',
        stepValue: sp.stepValue ?? 1,
        stepUnit: sp.stepUnit ?? 'hour',
        optStepValue: sp.stepValue ?? 1,
        optStepUnit: sp.stepUnit ?? 'hour',
        simRuns: 1,
        mcSeed: null,
        optMcRuns: 1,
        optMcSeed: null,
        objectives: [], constraints: [],
        optAlgo: 'NSGA-II', optPop: 50, optGen: 80,
        optResult: null,
      };
    }
  } catch {}

  // Migrate existing sessions: ensure inputEvents carry opt field defaults
  for (const key of Object.keys(sessions)) {
    const s = sessions[key] as any;
    if (Array.isArray(s.inputEvents)) {
      s.inputEvents = s.inputEvents.map((ev: any) => ({
        optimizeValue: false, valueBounds: [0, 1],
        optimizeTime: false, optimizeDays: false, optimizeDateRange: false,
        ...ev,
      }));
    }
  }
  return sessions;
}

export function useSession(pid: string) {
  // Read once: useRef(initModelSessions()) would parse every session again on each render.
  const [initialSessions] = useState(() => initModelSessions(pid));
  const modelSessionsRef = useRef<Record<string, ModelSession>>(initialSessions);
  // Guards against overwriting a restored session with stale initial-state values
  // before the model has finished loading.
  const sessionReadyRef = useRef(false);

  const persistSession = (key: string, session: ModelSession) => {
    modelSessionsRef.current[key] = session;
    const all = readMS(pid);
    all[key] = session;
    writeMS(pid, all);
  };

  const clearSession = (key: string) => {
    delete modelSessionsRef.current[key];
    const all = readMS(pid);
    delete all[key];
    writeMS(pid, all);
  };

  const getSession = (key: string): ModelSession | null =>
    modelSessionsRef.current[key] ?? null;

  return { modelSessionsRef, sessionReadyRef, persistSession, clearSession, getSession };
}
