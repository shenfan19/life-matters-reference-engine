// savedState.test.ts — saved interface state that is malformed must not stop the GUI from opening.
// A session with plans set to null once made every load end on a blank page until the site data was cleared.

import { describe, it, expect, beforeEach } from 'vitest';
import { normalizeSession } from '../components/sim_tab/useSession';
import {
  setAsideInterfaceState, restoreSetAsideState, takeSetAsideNotice, hasSetAsideState, guardBoot,
} from './savedState';

class MemoryStorage {
  private m = new Map<string, string>();
  getItem(k: string) { return this.m.has(k) ? this.m.get(k)! : null; }
  setItem(k: string, v: string) { this.m.set(k, String(v)); }
  removeItem(k: string) { this.m.delete(k); }
  clear() { this.m.clear(); }
  keys() { return [...this.m.keys()].sort(); }
  get length() { return this.m.size; }
  key(i: number) { return [...this.m.keys()][i] ?? null; }
}
const store = new MemoryStorage();
const g = globalThis as any;
g.localStorage = store;
g.window = g.window ?? { addEventListener: () => {} };

const complete = {
  inputEvents: [{ id: 'a' }], plans: [{ id: 'p', inputEvents: [] }], activePlanId: 'p',
  simStartDate: '2026-01-01', simEndDate: '2026-01-02', stepValue: 1, stepUnit: 'hour',
};

describe('normalizeSession', () => {
  it('keeps a complete session', () => {
    expect(normalizeSession(complete)).toMatchObject(complete);
  });
  it('refuses a session the simulation cannot restore', () => {
    expect(normalizeSession({ ...complete, plans: null })).toBeNull();
    expect(normalizeSession({ optResult: { pareto_front: [] } })).toBeNull();
    expect(normalizeSession({ ...complete, stepValue: 0 })).toBeNull();
    expect(normalizeSession('x')).toBeNull();
  });
  it('repairs optional fields of the wrong type', () => {
    const s = normalizeSession({ ...complete, objectives: null, optPop: 'many', mcSeed: 'x', optHistory: {}, plans: [{ id: 'p' }, 3] })!;
    expect(s.objectives).toEqual([]);
    expect(s.optPop).toBe(50);
    expect('mcSeed' in s).toBe(false);
    expect('optHistory' in s).toBe(false);
    expect(s.plans).toEqual([{ id: 'p', inputEvents: [] }]);
  });
});

describe('setting saved state aside', () => {
  beforeEach(() => store.clear());

  it('moves interface state aside, keeps language, and brings it back', () => {
    store.setItem('sim_persist', '{"selectedKey":"a.yaml"}');
    store.setItem('language', 'en');
    setAsideInterfaceState();
    expect(store.getItem('sim_persist')).toBeNull();
    expect(store.getItem('language')).toBe('en');
    expect(takeSetAsideNotice()).toBe(true);
    expect(takeSetAsideNotice()).toBe(false);
    restoreSetAsideState();
    expect(store.getItem('sim_persist')).toBe('{"selectedKey":"a.yaml"}');
    expect(hasSetAsideState()).toBe(false);
  });

  it('keeps what was set aside first when it happens again', () => {
    store.setItem('sim_persist', 'first');
    setAsideInterfaceState();
    store.setItem('sim_persist', 'second');
    setAsideInterfaceState();
    restoreSetAsideState();
    expect(store.getItem('sim_persist')).toBe('first');
  });

  it('sets state aside only after a load that did not settle', () => {
    store.setItem('sim_persist', 'x');
    store.setItem('lm_boot_pending', String(Date.now() - 2000));
    expect(guardBoot()).toBe(false);
    expect(store.getItem('sim_persist')).toBe('x');
    store.setItem('lm_boot_pending', String(Date.now() - 60000));
    expect(guardBoot()).toBe(true);
    expect(store.getItem('sim_persist')).toBeNull();
  });
});
