// useCorePersistedUI.ts: what the core keeps in the browser: the model tree on load, the model that was
// open last, the layout. What a module keeps (its results, its slice of the session of a model) is in the module.

import { useEffect, useRef, useState } from 'react';
import type { Dispatch, MutableRefObject, SetStateAction } from 'react';
import type { DataNode, ModelFile } from '../../types';
import { readSP, writeSP } from '../sim_tab/simUtils';
import { routeFor } from '../../core/projectStore';
import type { Recent } from '../../core/composition';

interface Params {
  storyTree: DataNode[];
  setExpandedKeys: Dispatch<SetStateAction<React.Key[]>>;
  expandedKeys: React.Key[];
  loadFileTree: () => Promise<void>;
  loadFileContent: (filePath: string, opts?: { preserveTab?: boolean }) => Promise<ModelFile | null>;
  selectedKey: string | null;
  sessionReadyRef: MutableRefObject<boolean>;
  sessionEditedRef: MutableRefObject<boolean>;
  mode: string;
  openSections: Set<string>;
  sectionWeights: Record<string, number>;
  // the pages of the project: the order of the rail, the buttons hidden from it, the page beside the main one
  railPages: string[];
  members: string[];
  sources: Record<string, string>;
  pickMany: boolean;
  // the main page: a view, and the plugin over it when one is open
  mainTab: string;
  mainPlugin: string | null;
  // the models and compositions the project opened, the last first
  history: Recent[];
  sidePage: string | null;
  sideShare: number;
  sideAt: 'left' | 'right';
  projectId: string;
}

export function useCorePersistedUI({
  storyTree, setExpandedKeys, expandedKeys, loadFileTree, loadFileContent,
  selectedKey, sessionReadyRef, sessionEditedRef,
  mode, openSections, sectionWeights, railPages, sidePage, sideShare, sideAt, members, sources, pickMany, projectId, mainTab, mainPlugin, history,
}: Params) {
  // ── load tree on mount + restore selected model ──────────────────────────────
  useEffect(() => {
    if (storyTree.length === 0) loadFileTree();
  }, []);

  const [firstKey] = useState<string | null>(() => routeFor(projectId)?.key ?? readSP(projectId)?.selectedKey ?? null);
  const initialSelectedKey = useRef<string | null>(firstKey);
  useEffect(() => {
    if (storyTree.length === 0) return;
    // Restore previously selected model
    const key = initialSelectedKey.current;
    if (key) { initialSelectedKey.current = null; loadFileContent(key, { preserveTab: true }); }
    // Remove stale expandedKeys that no longer exist in the current tree
    const collectFolderKeys = (nodes: DataNode[], acc: Set<React.Key>) => {
      nodes.forEach(n => { if (!n.isLeaf) { acc.add(n.key); if (n.children) collectFolderKeys(n.children, acc); } });
    };
    const validKeys = new Set<React.Key>();
    collectFolderKeys(storyTree, validKeys);
    setExpandedKeys(prev => prev.filter(k => validKeys.has(k)));
  }, [storyTree]);

  // ── reset session-ready flag on selection change ─────────────────────────────
  useEffect(() => {
    sessionReadyRef.current = false;
    sessionEditedRef.current = false;
  }, [selectedKey]);

  // ── persist the UI state of the project (selection, mode, layout, pages) ────────────────────────
  useEffect(() => {
    const current = readSP(projectId) || {};
    writeSP(projectId, {
      ...current, selectedKey, mode, openSections: [...openSections], sectionWeights, expandedKeys,
      railPages, sidePage, sideShare, sideAt, members, sources, pickMany, mainTab, mainPlugin, history,
    });
  }, [selectedKey, mode, openSections, sectionWeights, expandedKeys, railPages, sidePage, sideShare, sideAt, members, sources, pickMany, mainTab, mainPlugin, history]);
}
