// projectStore.test.ts — projects keep their state apart, 1.x state moves into the first project, and the layout
// of panes stays well formed whatever is done to its tabs.

import { describe, it, expect, beforeEach } from 'vitest';
import {
  loadWorkbench, spKey, msKey, normalizeLayout, removeTab, insertTab, splitWithTab, leaves, leafOfTab,
  exportProject, importProject, copyProjectStorage, dropProjectStorage, type Pane,
} from './projectStore';

class MemoryStorage {
  private m = new Map<string, string>();
  getItem(k: string) { return this.m.has(k) ? this.m.get(k)! : null; }
  setItem(k: string, v: string) { this.m.set(k, String(v)); }
  removeItem(k: string) { this.m.delete(k); }
  clear() { this.m.clear(); }
  get length() { return this.m.size; }
  key(i: number) { return [...this.m.keys()][i] ?? null; }
}
const store = new MemoryStorage();
(globalThis as any).localStorage = store;

const leaf = (id: string, tabs: string[]): Pane => ({ kind: 'leaf', id, tabs, active: tabs[0] ?? null });

describe('the first load of 2.0', () => {
  beforeEach(() => store.clear());

  it('moves what 1.x kept for the page into one project', () => {
    store.setItem('sim_persist', '{"selectedKey":"a.yaml"}');
    store.setItem('lm_model_sessions', '{"a.yaml":{}}');
    const wb = loadWorkbench();
    expect(wb.projects).toHaveLength(1);
    const pid = wb.projects[0].id;
    expect(store.getItem(spKey(pid))).toBe('{"selectedKey":"a.yaml"}');
    expect(store.getItem(msKey(pid))).toBe('{"a.yaml":{}}');
    expect(store.getItem('sim_persist')).toBeNull();
    expect(store.getItem('lm_model_sessions')).toBeNull();
    expect(loadWorkbench()).toEqual(wb);
  });

  it('gives the rail order and hidden buttons of 1.x to the first project', () => {
    store.setItem('lm_rail_order', '["simulation","intro"]');
    store.setItem('lm_rail_hidden', '["optimization"]');
    const pid = loadWorkbench().projects[0].id;
    expect(JSON.parse(store.getItem(spKey(pid))!)).toMatchObject({ railOrder: ['simulation', 'intro'], railHidden: ['optimization'] });
    expect(store.getItem('lm_rail_order')).toBeNull();
    expect(store.getItem('lm_rail_hidden')).toBeNull();
  });

  it('keeps the rail a project already chose', () => {
    const pid = loadWorkbench().projects[0].id;
    store.setItem(spKey(pid), '{"railOrder":["intro"]}');
    store.setItem('lm_rail_order', '["simulation"]');
    loadWorkbench();
    expect(JSON.parse(store.getItem(spKey(pid))!).railOrder).toEqual(['intro']);
    expect(store.getItem('lm_rail_order')).toBeNull();
  });

  it('starts one empty project in a fresh browser', () => {
    const wb = loadWorkbench();
    expect(wb.projects).toHaveLength(1);
    expect(leaves(wb.layout)[0].tabs).toEqual([wb.projects[0].id]);
  });
});

describe('the layout', () => {
  it('puts every project in exactly one pane when read back', () => {
    const raw = { kind: 'split', id: 's', dir: 'row', sizes: [3, 1], children: [leaf('a', ['p1', 'p1', 'gone']), leaf('b', [])] };
    const l = normalizeLayout(raw, ['p1', 'p2']);
    expect(l).toEqual({ kind: 'leaf', id: 'a', tabs: ['p1', 'p2'], active: 'p1' });
  });

  it('splits a pane and collapses the split when the new pane empties', () => {
    const start = leaf('a', ['p1', 'p2']);
    const { layout, leafId } = splitWithTab(start, 'a', 'p2', 'right');
    expect(layout.kind).toBe('split');
    expect(leafOfTab(layout, 'p2')?.id).toBe(leafId);
    expect(leafOfTab(layout, 'p1')?.id).toBe('a');
    const back = removeTab(layout, 'p2');
    expect(back).toEqual({ kind: 'leaf', id: 'a', tabs: ['p1'], active: 'p1' });
  });

  it('adds a sibling instead of nesting a split in the same direction', () => {
    const one = splitWithTab(leaf('a', ['p1', 'p2', 'p3']), 'a', 'p2', 'right').layout;
    const two = splitWithTab(one, 'a', 'p3', 'left').layout;
    expect(two.kind === 'split' && two.children.length).toBe(3);
    expect(two.kind === 'split' && two.sizes.reduce((x, y) => x + y, 0)).toBeCloseTo(1);
  });

  it('does not split a pane by its only tab', () => {
    const start = leaf('a', ['p1']);
    expect(splitWithTab(start, 'a', 'p1', 'right').layout).toBe(start);
  });

  it('moves a tab between panes and shows it', () => {
    const start: Pane = { kind: 'split', id: 's', dir: 'row', sizes: [0.5, 0.5], children: [leaf('a', ['p1', 'p2']), leaf('b', ['p3'])] };
    const moved = insertTab(removeTab(start, 'p2'), 'b', 'p2', 0);
    expect(leafOfTab(moved, 'p2')?.id).toBe('b');
    expect(leaves(moved).find(l => l.id === 'b')?.active).toBe('p2');
  });

  it('keeps the root pane when its last tab closes', () => {
    expect(removeTab(leaf('a', ['p1']), 'p1')).toEqual({ kind: 'leaf', id: 'a', tabs: [], active: null });
  });
});

describe('a project as a file', () => {
  beforeEach(() => store.clear());

  it('opens again with the same state under a new project', () => {
    store.setItem(spKey('p1'), '{"selectedKey":"a.yaml"}');
    store.setItem(msKey('p1'), '{"a.yaml":{"plans":[]}}');
    const text = JSON.stringify(exportProject('p1', 'Glucose', '2.0.0'));
    expect(importProject(text, 'p2')).toBe('Glucose');
    expect(JSON.parse(store.getItem(spKey('p2'))!)).toEqual({ selectedKey: 'a.yaml' });
    expect(JSON.parse(store.getItem(msKey('p2'))!)).toEqual({ 'a.yaml': { plans: [] } });
  });

  it('refuses a file that is not a project', () => {
    expect(() => importProject('{"format":"other"}', 'p2')).toThrow();
    expect(() => importProject('nope', 'p2')).toThrow();
    expect(() => importProject('{"format":"lm-project","version":99}', 'p2')).toThrow();
  });

  it('copies and drops the state of one project only', () => {
    store.setItem(spKey('p1'), '{}');
    copyProjectStorage('p1', 'p2');
    dropProjectStorage('p1');
    expect(store.getItem(spKey('p1'))).toBeNull();
    expect(store.getItem(spKey('p2'))).toBe('{}');
  });
});
