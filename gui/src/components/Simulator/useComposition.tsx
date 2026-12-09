// useComposition.ts — the models a project selects together and runs as one (ADR 0174).
//
// Owns: nothing; the members, the sources and the multi-select switch are state of the core (useCore), kept with the
//   project, and the composition itself is built by the backend when its key is loaded (useFileTree).
// Returns: how a click in the model library selects, how members are added, removed and ordered, and how the
//   member a block of settings comes from is changed.
//
// One selection per project: a click selects one model; Ctrl or Cmd with a click adds a model to the selection or
// takes it out, Shift with a click adds the models between the last one clicked and this one; with two models or
// more the project opens their composition. A plugin that takes several models gets the same selection.
//
// When the selection changes, the settings edited by hand on what was open go with it to the new composition, unless
// that set of models has a session of its own; what they refer to that the new composition lacks is listed and
// removed after a confirmation. Changing the source of a block reloads the composition, after a confirmation when its
// settings were edited by hand, because they would be lost.

import { useCallback, useRef } from 'react';
import { Modal, message } from 'antd';
import { API_BASE } from '../sim_tab/simUtils';
import type { ModelFile, ModelSession } from '../../types';
import {
  compositionKey, isCompositionKey, missingRefs, dropMissingRefs, type Block, type Composition, type PickChain,
  type Sources,
} from '../../core/composition';

export interface PickModifiers { add: boolean; range: boolean }

interface Params {
  members: string[];
  setMembers: (m: string[]) => void;
  sources: Sources;
  setSources: (s: Sources) => void;
  // what loadFileContent reads for a composition key; set before a composition is loaded
  compositionRef: React.MutableRefObject<Composition | null>;
  selectedKey: string | null;
  setSelectedKey: (key: string | null) => void;
  loadFileContent: (path: string, opts?: { preserveTab?: boolean }) => Promise<ModelFile | null>;
  sessions: React.MutableRefObject<Record<string, ModelSession>>;
  persistSession: (key: string, s: ModelSession) => void;
  reloadModel: () => void;
  // the selection being made one model at a time; a click with Ctrl or Shift or a checkbox continues it, any other
  // way of selecting starts a new one
  chain: React.MutableRefObject<PickChain>;
  t: (key: string, params?: Record<string, string | number>) => string;
}

// a model imported into the browser session is not a file, so it cannot be imported by a composition
const importable = (key: string) => !key.startsWith('session/');

export function useComposition({
  members, setMembers, sources, setSources, compositionRef, selectedKey, setSelectedKey, loadFileContent,
  sessions, persistSession, reloadModel, chain, t,
}: Params) {
  const anchor = useRef<string | null>(null);

  // the models selected now: the members of the composition, or the one model open
  const selected: string[] = members.length >= 2
    ? members
    : selectedKey && !isCompositionKey(selectedKey) ? [selectedKey] : [];

  const confirm = (title: string, lines: string[]) => new Promise<boolean>(resolve => {
    Modal.confirm({
      title, okText: t('common.confirm'), cancelText: t('common.cancel'),
      content: lines.length ? <div style={{ maxHeight: 240, overflowY: 'auto', fontFamily: 'monospace' }}>{lines.map(l => <div key={l}>{l}</div>)}</div> : null,
      onOk: () => resolve(true), onCancel: () => resolve(false),
    });
  });

  // `withSources`, when given, are the sources to open the composition with, as the history keeps them
  const apply = useCallback(async (next: string[], withSources?: Sources) => {
    const keys = [...new Set(next)];
    if (keys.length === 0) return;
    if (keys.length === 1) {
      compositionRef.current = null;
      setMembers([]);
      if (keys[0] !== selectedKey) { setSelectedKey(keys[0]); await loadFileContent(keys[0], { preserveTab: true }); }
      return;
    }
    if (!keys.every(importable)) { message.warning(t('sim.combo.not_importable')); return; }
    const key = compositionKey(keys);
    const kept: Sources = Object.fromEntries(Object.entries(withSources ?? sources).filter(([, v]) => v === '' || keys.includes(v!)));
    // the settings edited by hand go with the selection, unless the new set of models has its own
    const from = selectedKey && selectedKey !== key ? sessions.current[selectedKey] : undefined;
    if (from?.userEdited && !sessions.current[key]) {
      try {
        const r = await fetch(`${API_BASE}/composition`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ members: keys, sources: kept }),
        });
        const d = await r.json();
        const vars = new Set(Object.keys(d?.resolved?.variables ?? {}));
        if (d?.resolved) {
          const missing = missingRefs(from, vars);
          if (missing.length && !(await confirm(t('sim.combo.drop_refs', { n: missing.length }), missing))) return;
          persistSession(key, dropMissingRefs(from, vars));
        }
      } catch { /* the composition opens with the settings of its sources */ }
    }
    compositionRef.current = { members: keys, sources: kept };
    setMembers(keys);
    setSources(kept);
    if (key !== selectedKey) setSelectedKey(key);
    await loadFileContent(key, { preserveTab: true });
  }, [sources, selectedKey, sessions, persistSession, compositionRef, setMembers, setSources, setSelectedKey, loadFileContent, t]); // eslint-disable-line react-hooks/exhaustive-deps

  // a selection made at once, by a plain click, the picker, a plugin or the bar: it starts a new selection
  const select = useCallback((next: string[], withSources?: Sources) => {
    chain.current = { stepping: false, open: true, key: null };
    return apply(next, withSources);
  }, [apply, chain]);
  // a step of a selection made one model at a time
  const step = useCallback((next: string[]) => {
    chain.current = { ...chain.current, stepping: true };
    return apply(next);
  }, [apply, chain]);

  // a model added to the selection, or taken out of it
  const toggle = useCallback((key: string) => {
    anchor.current = key;
    step(selected.includes(key) ? selected.filter(k => k !== key) : [...selected, key]);
  }, [selected, step]);

  // a click in the library; `order` is the models as the library shows them, for a range
  const pick = useCallback((key: string, mods: PickModifiers, order: string[]) => {
    if (mods.range && anchor.current && order.includes(anchor.current) && order.includes(key)) {
      const [a, b] = [order.indexOf(anchor.current), order.indexOf(key)].sort((x, y) => x - y);
      const range = order.slice(a, b + 1);
      step([...selected, ...range.filter(k => !selected.includes(k))]);
      return;
    }
    if (mods.add) { toggle(key); return; }
    anchor.current = key;
    select([key]);
  }, [selected, select, step, toggle]);

  // the members in another order: the same composition, its imports in that order
  const reorder = useCallback((next: string[]) => {
    if (next.length !== members.length || !next.every(k => members.includes(k))) return;
    compositionRef.current = { members: next, sources };
    setMembers(next);
    if (selectedKey) loadFileContent(selectedKey, { preserveTab: true });
  }, [members, sources, selectedKey, compositionRef, setMembers, loadFileContent]);

  // the member a block of settings comes from, '' for none
  const setSource = useCallback(async (block: Block, value: string) => {
    if (!selectedKey || !isCompositionKey(selectedKey)) return;
    if (sessions.current[selectedKey]?.userEdited && !(await confirm(t('sim.combo.source_confirm'), []))) return;
    const next = { ...sources, [block]: value };
    // choosing where a block comes from uses the selection, as editing a setting does
    chain.current = { ...chain.current, open: false };
    compositionRef.current = { members, sources: next };
    setSources(next);
    reloadModel();
  }, [selectedKey, sessions, sources, members, compositionRef, setSources, reloadModel, t]); // eslint-disable-line react-hooks/exhaustive-deps

  // a composition a link names, with its sources, as the link has it
  const openLinked = useCallback((c: Composition) => {
    compositionRef.current = c;
    setMembers(c.members);
    setSources(c.sources);
    const key = compositionKey(c.members);
    setSelectedKey(key);
    loadFileContent(key, { preserveTab: true });
  }, [compositionRef, setMembers, setSources, setSelectedKey, loadFileContent]);

  return { selected, pick, toggle, select, reorder, setSource, openLinked };
}

export type CompositionApi = ReturnType<typeof useComposition>;
