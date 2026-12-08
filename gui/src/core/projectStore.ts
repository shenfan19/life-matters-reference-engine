// projectStore.ts — what the browser keeps per project, and the workbench that holds the projects (ADR 0169).
//
// A project is one tab of the workbench: its own selected model, run settings, sessions of every model it opened,
// results and layout. Each project keeps its interface state under its own keys, so two projects can open the same
// model with different regimens and neither overwrites the other:
//   lm_p:<id>:sim_persist      selected model, layout, the pages the project shows and the page beside the main
//                              one, the curves of the last simulation
//   lm_p:<id>:model_sessions   per model: regimens, plans, objectives, optimization results
// The workbench, under lm_workbench, holds the list of projects with their names and how the tabs are laid out.
//
// 1.x kept the same state once for the whole page under sim_persist and lm_model_sessions. The first load of 2.0
// moves both into a first project, so nothing the user had is lost. The order and the hidden buttons of the view
// rail, which 1.x kept for the page under lm_rail_order and lm_rail_hidden, go into the first project as well.

import { readJsonObject } from './savedState';
import { getInitialRoute, type PageRoute } from './urlRoute';

export const PROJECT_PREFIX = 'lm_p:';
export const WORKBENCH_KEY = 'lm_workbench';
const LEGACY_SP = 'sim_persist';
const LEGACY_MS = 'lm_model_sessions';
const LEGACY_RAIL_ORDER = 'lm_rail_order';
const LEGACY_RAIL_HIDDEN = 'lm_rail_hidden';

export const spKey = (pid: string) => `${PROJECT_PREFIX}${pid}:sim_persist`;
export const msKey = (pid: string) => `${PROJECT_PREFIX}${pid}:model_sessions`;

// ── layout ──────────────────────────────────────────────────────────────────────
// A pane shows the tabs of some projects, one at a time. A split lays panes, or further splits, side by side
// (row) or one above the other (column); sizes are the shares of each child and add up to 1.
export interface LeafPane { kind: 'leaf'; id: string; tabs: string[]; active: string | null }
export interface SplitPane { kind: 'split'; id: string; dir: 'row' | 'column'; children: Pane[]; sizes: number[] }
export type Pane = LeafPane | SplitPane;

export interface ProjectMeta { id: string; name: string }

export interface WorkbenchState {
  projects: ProjectMeta[];
  layout: Pane;
  // the pane whose tab gets new projects and drives the address bar and the status bar
  focus: string;
}

export const newId = (prefix: string) => `${prefix}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

const isObj = (v: unknown): v is Record<string, any> => !!v && typeof v === 'object' && !Array.isArray(v);

export function leaves(p: Pane): LeafPane[] {
  return p.kind === 'leaf' ? [p] : p.children.flatMap(leaves);
}

export function findLeaf(p: Pane, id: string): LeafPane | null {
  return leaves(p).find(l => l.id === id) ?? null;
}

export function leafOfTab(p: Pane, tab: string): LeafPane | null {
  return leaves(p).find(l => l.tabs.includes(tab)) ?? null;
}

// A layout read from storage, with every project in exactly one pane, no empty pane unless it is the only one,
// no split with a single child, and sizes that add up to 1. Projects no pane shows go to the first pane.
export function normalizeLayout(raw: unknown, projectIds: string[]): Pane {
  const seen = new Set<string>();
  const known = new Set(projectIds);
  const walk = (n: unknown): Pane | null => {
    if (!isObj(n) || typeof n.id !== 'string') return null;
    if (n.kind === 'leaf') {
      const tabs: string[] = [];
      (Array.isArray(n.tabs) ? n.tabs : []).forEach((t: unknown) => {
        if (typeof t === 'string' && known.has(t) && !seen.has(t)) { seen.add(t); tabs.push(t); }
      });
      if (!tabs.length) return null;
      const active = typeof n.active === 'string' && tabs.includes(n.active) ? n.active : tabs[0];
      return { kind: 'leaf', id: n.id, tabs, active };
    }
    if (n.kind === 'split' && (n.dir === 'row' || n.dir === 'column') && Array.isArray(n.children)) {
      const kids: Pane[] = [];
      const sizes: number[] = [];
      n.children.forEach((c: unknown, i: number) => {
        const k = walk(c);
        if (!k) return;
        kids.push(k);
        const s = Array.isArray(n.sizes) ? Number(n.sizes[i]) : NaN;
        sizes.push(Number.isFinite(s) && s > 0 ? s : 1);
      });
      if (!kids.length) return null;
      if (kids.length === 1) return kids[0];
      const sum = sizes.reduce((a, b) => a + b, 0);
      return { kind: 'split', id: n.id, dir: n.dir, children: kids, sizes: sizes.map(s => s / sum) };
    }
    return null;
  };
  let root = walk(raw);
  const missing = projectIds.filter(id => !seen.has(id));
  if (!root) root = { kind: 'leaf', id: newId('pane'), tabs: [], active: null };
  if (missing.length) {
    const first = leaves(root)[0];
    first.tabs.push(...missing);
    if (!first.active) first.active = first.tabs[0];
  }
  return root;
}

// Removes a tab from the layout; a pane left empty goes, and a split left with one child gives way to it.
// The root pane stays even when empty.
export function removeTab(root: Pane, tab: string): Pane {
  const walk = (n: Pane): Pane | null => {
    if (n.kind === 'leaf') {
      if (!n.tabs.includes(tab)) return n;
      const i = n.tabs.indexOf(tab);
      const tabs = n.tabs.filter(t => t !== tab);
      if (!tabs.length) return null;
      const active = n.active === tab ? tabs[Math.min(i, tabs.length - 1)] : n.active;
      return { ...n, tabs, active };
    }
    const kids: Pane[] = []; const sizes: number[] = [];
    n.children.forEach((c, i) => { const k = walk(c); if (k) { kids.push(k); sizes.push(n.sizes[i]); } });
    if (!kids.length) return null;
    if (kids.length === 1) return kids[0];
    const sum = sizes.reduce((a, b) => a + b, 0);
    return { ...n, children: kids, sizes: sizes.map(s => s / sum) };
  };
  return walk(root) ?? { kind: 'leaf', id: root.kind === 'leaf' ? root.id : newId('pane'), tabs: [], active: null };
}

// Puts a tab into a pane before the tab at `index` (at the end when index is past the last tab) and shows it.
export function insertTab(root: Pane, leafId: string, tab: string, index: number): Pane {
  const walk = (n: Pane): Pane => {
    if (n.kind === 'leaf') {
      if (n.id !== leafId) return n;
      const tabs = n.tabs.filter(t => t !== tab);
      tabs.splice(Math.max(0, Math.min(index, tabs.length)), 0, tab);
      return { ...n, tabs, active: tab };
    }
    return { ...n, children: n.children.map(walk) };
  };
  return walk(root);
}

// Moves a tab next to a pane: a new pane with the tab takes the given side of the target pane, which splits.
// A split in the same direction as the parent becomes a sibling in that parent instead of a nested split.
export function splitWithTab(root: Pane, targetLeafId: string, tab: string, side: 'left' | 'right' | 'top' | 'bottom'): { layout: Pane; leafId: string } {
  const fresh: LeafPane = { kind: 'leaf', id: newId('pane'), tabs: [tab], active: tab };
  const dir: 'row' | 'column' = side === 'left' || side === 'right' ? 'row' : 'column';
  const before = side === 'left' || side === 'top';
  // a pane is not split by its only tab: there would be nothing left on the other side
  const target = findLeaf(root, targetLeafId);
  if (!target || (target.tabs.length === 1 && target.tabs[0] === tab)) return { layout: root, leafId: targetLeafId };
  const without = removeTab(root, tab);
  if (!findLeaf(without, targetLeafId)) return { layout: root, leafId: targetLeafId };
  const walk = (n: Pane, parent: SplitPane | null): Pane => {
    if (n.kind === 'leaf') {
      if (n.id !== targetLeafId) return n;
      if (parent && parent.dir === dir) return n; // handled by the parent
      return { kind: 'split', id: newId('split'), dir, children: before ? [fresh, n] : [n, fresh], sizes: [0.5, 0.5] };
    }
    const at = n.children.findIndex(c => c.kind === 'leaf' && c.id === targetLeafId);
    if (at >= 0 && n.dir === dir) {
      const children = [...n.children];
      const sizes = [...n.sizes];
      const half = sizes[at] / 2;
      sizes[at] = half;
      children.splice(before ? at : at + 1, 0, fresh);
      sizes.splice(before ? at : at + 1, 0, half);
      return { ...n, children, sizes };
    }
    return { ...n, children: n.children.map(c => walk(c, n)) };
  };
  return { layout: walk(without, null), leafId: fresh.id };
}

export function setSizes(root: Pane, splitId: string, sizes: number[]): Pane {
  const walk = (n: Pane): Pane => n.kind === 'leaf' ? n
    : n.id === splitId ? { ...n, sizes } : { ...n, children: n.children.map(walk) };
  return walk(root);
}

export function activate(root: Pane, leafId: string, tab: string): Pane {
  const walk = (n: Pane): Pane => n.kind === 'leaf'
    ? (n.id === leafId && n.tabs.includes(tab) ? { ...n, active: tab } : n)
    : { ...n, children: n.children.map(walk) };
  return walk(root);
}

// ── the workbench in storage ────────────────────────────────────────────────────

function readWorkbenchRaw(): WorkbenchState | null {
  const raw = readJsonObject(WORKBENCH_KEY);
  if (!raw || !Array.isArray(raw.projects)) return null;
  const projects: ProjectMeta[] = raw.projects
    .filter((p: unknown) => isObj(p) && typeof p.id === 'string' && /^[A-Za-z0-9_-]+$/.test(p.id))
    .map((p: any) => ({ id: p.id, name: typeof p.name === 'string' ? p.name : '' }));
  if (!projects.length) return null;
  const layout = normalizeLayout(raw.layout, projects.map(p => p.id));
  const focus = typeof raw.focus === 'string' && findLeaf(layout, raw.focus) ? raw.focus : leaves(layout)[0].id;
  return { projects, layout, focus };
}

// The workbench as stored, or, on the first load, one project that takes over what 1.x kept for the page.
export function loadWorkbench(): WorkbenchState {
  const stored = readWorkbenchRaw();
  if (stored) { moveLegacyRail(stored.projects[0].id); return stored; }
  const id = newId('p');
  try {
    const sp = localStorage.getItem(LEGACY_SP);
    const ms = localStorage.getItem(LEGACY_MS);
    if (sp !== null) { localStorage.setItem(spKey(id), sp); localStorage.removeItem(LEGACY_SP); }
    if (ms !== null) { localStorage.setItem(msKey(id), ms); localStorage.removeItem(LEGACY_MS); }
  } catch { /* storage full or unavailable: the project starts empty */ }
  moveLegacyRail(id);
  const leaf: LeafPane = { kind: 'leaf', id: newId('pane'), tabs: [id], active: id };
  const state = { projects: [{ id, name: '' }], layout: leaf, focus: leaf.id };
  saveWorkbench(state);
  return state;
}

// The rail order and hidden buttons 1.x kept for the page become those of the given project, unless it has its own.
function moveLegacyRail(pid: string): void {
  try {
    const order = localStorage.getItem(LEGACY_RAIL_ORDER);
    const hidden = localStorage.getItem(LEGACY_RAIL_HIDDEN);
    if (order === null && hidden === null) return;
    const sp = readJsonObject(spKey(pid)) ?? {};
    const ids = (raw: string | null) => {
      try { const v = JSON.parse(raw ?? '[]'); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : []; } catch { return []; }
    };
    if (!('railOrder' in sp)) sp.railOrder = ids(order);
    if (!('railHidden' in sp)) sp.railHidden = ids(hidden);
    localStorage.setItem(spKey(pid), JSON.stringify(sp));
    localStorage.removeItem(LEGACY_RAIL_ORDER);
    localStorage.removeItem(LEGACY_RAIL_HIDDEN);
  } catch { /* the project keeps the default rail */ }
}

export function saveWorkbench(state: WorkbenchState): void {
  try { localStorage.setItem(WORKBENCH_KEY, JSON.stringify(state)); } catch { /* the layout is just not remembered */ }
}

export function dropProjectStorage(pid: string): void {
  try { localStorage.removeItem(spKey(pid)); localStorage.removeItem(msKey(pid)); } catch { /* nothing to drop */ }
}

export function copyProjectStorage(from: string, to: string): void {
  try {
    const sp = localStorage.getItem(spKey(from));
    const ms = localStorage.getItem(msKey(from));
    if (sp !== null) localStorage.setItem(spKey(to), sp);
    if (ms !== null) localStorage.setItem(msKey(to), ms);
  } catch { /* the copy starts empty */ }
}

// ── the link the page was opened with ───────────────────────────────────────────
// A link names one model and view. It belongs to the project that is in front when the page opens; the others
// restore what they kept.
let bootProject: string | null | undefined;
export function setBootProject(pid: string | null): void {
  if (bootProject === undefined) bootProject = pid;
}
export function routeFor(pid: string): PageRoute | null {
  return pid === bootProject ? getInitialRoute() : null;
}

// ── a project as a file ─────────────────────────────────────────────────────────
// Everything a project keeps, so it opens again as it was: the selected model and layout, the sessions of every
// model it opened with their regimens, plans, objectives and optimization results, and the curves of the last run.
export const PROJECT_FILE_FORMAT = 'lm-project';
export const PROJECT_FILE_VERSION = 1;

export interface ProjectFile {
  format: typeof PROJECT_FILE_FORMAT;
  version: number;
  name: string;
  saved: string;
  engine: string;
  sim_persist: Record<string, any> | null;
  model_sessions: Record<string, any> | null;
}

export function exportProject(pid: string, name: string, engineVersion: string): ProjectFile {
  return {
    format: PROJECT_FILE_FORMAT,
    version: PROJECT_FILE_VERSION,
    name,
    saved: new Date().toISOString(),
    engine: engineVersion,
    sim_persist: readJsonObject(spKey(pid)),
    model_sessions: readJsonObject(msKey(pid)),
  };
}

// Reads a project file into the storage of a new project. Returns its name, or throws with what is wrong.
export function importProject(text: string, pid: string): string {
  let raw: unknown;
  try { raw = JSON.parse(text); } catch { throw new Error('not JSON'); }
  if (!isObj(raw) || raw.format !== PROJECT_FILE_FORMAT) throw new Error('not an LM project file');
  if (typeof raw.version !== 'number' || raw.version > PROJECT_FILE_VERSION) throw new Error(`project file version ${raw.version} is newer than this engine reads`);
  try {
    if (isObj(raw.sim_persist)) localStorage.setItem(spKey(pid), JSON.stringify(raw.sim_persist));
    if (isObj(raw.model_sessions)) localStorage.setItem(msKey(pid), JSON.stringify(raw.model_sessions));
  } catch { throw new Error('the browser storage is full'); }
  return typeof raw.name === 'string' ? raw.name : '';
}
