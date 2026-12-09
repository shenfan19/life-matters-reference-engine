// composition.ts — a composition of models (ADR 0174): models selected together, run as one.
//
// A composition is a scenario file that is not written. Its members are imported in their order, and three blocks of
// settings each come from one member: the simulation settings, the plans, and the optimization block. The backend
// builds and resolves it (POST /api/composition); here are the key a composition is known by, its sources, and the
// check of what a saved session refers to.

// the settings a composition takes from one member each
export const BLOCKS = ['simulation', 'plans', 'optimization'] as const;
export type Block = typeof BLOCKS[number];

// For each block, the member it comes from: a member key, '' for none, or absent for the first member that has it.
export type Sources = Partial<Record<Block, string>>;

export interface Composition {
  members: string[];
  sources: Sources;
}

// What the backend answers besides the model: the sources it took, which blocks each member has, and the conflicts.
export interface CompositionInfo extends Composition {
  // the sources the backend used, null for a block no member has or that was set to none
  taken: Record<Block, string | null>;
  blocks: Record<string, Record<Block, boolean>>;
  // variables that equations of more than one file update, and variables the members declare with different types
  sharedWrites: { variable: string; files: string[] }[];
  typeMismatch: { variable: string; types: Record<string, string> }[];
  // the composition as a scenario file
  yamlText: string;
  // the members declare a variable with different types, so it cannot be run
  blocked: boolean;
  error?: string;
}

// the name a composition runs under (routes/composition.py)
export const COMPOSITION_NAME = 'composition';

// What a run or an optimization names the model by: the file of a model, or the data of a composition.
export function runModel(model: { key: string; folder?: string; rawContent?: any; composition?: unknown; content?: any }) {
  if (model.composition) return { model_name: COMPOSITION_NAME, folder: null, model: model.rawContent };
  const name = model.key.split('/').pop()?.replace(/\.ya?ml$/i, '') || model.content?.metadata?.name;
  return { model_name: name, folder: model.folder ?? null };
}

const PREFIX = 'composition/';

// A composition is known by its set of members, whatever their order, so ticking the same models again finds the
// session of that set. The order of the members and the sources are kept with the project.
export const compositionKey = (members: string[]) => PREFIX + [...members].sort().join('|');
export const isCompositionKey = (key: string | null | undefined): boolean => !!key && key.startsWith(PREFIX);

// The short name of a member, its file name without the suffix.
export const memberName = (key: string) => key.split('/').pop()!.replace(/\.ya?ml$/i, '');

// The members a composition key names, in the order of the key.
export const membersOfKey = (key: string): string[] => isCompositionKey(key) ? key.slice(PREFIX.length).split('|') : [key];

// One entry of the models a project opened: a model, members of one, or a composition with its members in order and
// its sources as they were last used.
export interface Recent {
  members: string[];
  sources: Sources;
}

// the most entries a project keeps
export const HISTORY_MAX = 20;

// the key an entry is opened under: the model, or the composition of its members
export const recentKey = (r: Recent) => r.members.length >= 2 ? compositionKey(r.members) : r.members[0];

// The history with an entry put first; an entry for the same model or the same set of members is replaced, so a
// composition comes back with the order and the sources it was last used with. `replaces` is the key of an entry the
// new one stands for, a step of the same selection made one model at a time, and it is taken out too.
export function withRecent(history: Recent[], entry: Recent, replaces: string | null = null): Recent[] {
  const key = recentKey(entry);
  return [entry, ...history.filter(r => recentKey(r) !== key && recentKey(r) !== replaces)].slice(0, HISTORY_MAX);
}

// A selection made one model at a time: a plain click, or the picker, starts it, and Ctrl, Shift and the checkboxes
// add a model or take one out. Each step opens the model or composition it gives, so the pages follow without a button
// to confirm. The steps are one selection until it is used, by editing a setting or starting a run.
export interface PickChain {
  // the last change came from Ctrl, Shift or a checkbox
  stepping: boolean;
  // nothing has been edited or run on the selection since its last step
  open: boolean;
  // the entry of the history this selection made, which its next step replaces; null when the entry was already in
  // the history before, so an entry the user had is never taken away
  key: string | null;
}

export const NO_CHAIN: PickChain = { stepping: false, open: false, key: null };

// The variables a saved session refers to that are not among the given ones: in the plans and their events, the
// input events, the objectives and the constraints. Each is an object with a `variable` field somewhere in the session.
export function missingRefs(session: unknown, variables: Set<string>): string[] {
  const missing = new Set<string>();
  const walk = (v: unknown) => {
    if (Array.isArray(v)) { v.forEach(walk); return; }
    if (v && typeof v === 'object') {
      const o = v as Record<string, unknown>;
      if (typeof o.variable === 'string' && !variables.has(o.variable)) missing.add(o.variable);
      Object.entries(o).forEach(([k, x]) => { if (k !== 'optResult' && k !== 'optHistory') walk(x); });
    }
  };
  walk(session);
  return [...missing].sort();
}

// The session without the entries that refer to variables not among the given ones. A result of an optimization is
// dropped as a whole when anything was removed, because it was found for the settings as they were.
export function dropMissingRefs<T>(session: T, variables: Set<string>): T {
  const prune = (v: unknown): unknown => {
    if (Array.isArray(v)) {
      return v
        .filter(x => !(x && typeof x === 'object' && typeof (x as any).variable === 'string' && !variables.has((x as any).variable)))
        .map(prune);
    }
    if (v && typeof v === 'object') {
      return Object.fromEntries(Object.entries(v as Record<string, unknown>).map(([k, x]) =>
        [k, k === 'optResult' || k === 'optHistory' ? x : prune(x)]));
    }
    return v;
  };
  const out = prune(session) as any;
  if (missingRefs(session, variables).length > 0) { out.optResult = null; out.optHistory = []; }
  return out as T;
}
