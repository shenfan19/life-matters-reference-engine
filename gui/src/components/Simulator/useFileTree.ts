// useFileTree.ts — model file tree loading + selection
//
// Owns: treeLoading, selectedKey, runningModelKey
// Receives: storyTree setters/props from App, t
// Returns: tree/content loading + selection handlers
//
// Does NOT know about session/builder models (gui's "recently imported YAML"
// cache) — that's useBuilderState.ts, which consumes loadFileContent/setSelectedKey
// from here to resolve session-backed keys (navigateToRunning/reloadFromYAML).

import { useState } from 'react';
import { message } from 'antd';
import type { Dispatch, SetStateAction } from 'react';
import type { DataNode, ModelFile } from '../../types';
import { API_BASE, readSP } from '../sim_tab/simUtils';
import { routeFor } from '../../core/projectStore';
import { isCompositionKey, compositionKey, memberName, type Composition, type CompositionInfo } from '../../core/composition';

interface UseFileTreeParams {
  storyTree: DataNode[];
  setStoryTree: (tree: DataNode[]) => void;
  setExpandedKeys: Dispatch<SetStateAction<React.Key[]>>;
  setLoadedModels: Dispatch<SetStateAction<Record<string, ModelFile>>>;
  setConfirmedModel: (model: ModelFile | null) => void;
  onModelSelect: (model: ModelFile | null) => void;
  setCenterTab: (tab: 'intro' | 'simulation' | 'optimization' | 'builder') => void;
  t: (key: string, params?: Record<string, string | number>) => string;
  projectId: string;
  // the members and sources of the project's composition, read when a composition key is loaded (ADR 0174)
  compositionOf: () => Composition | null;
}

// The model tree is the same for every project. Projects that open together ask for it at once; they share
// one request instead of each walking the library.
let treeRequest: Promise<any> | null = null;
function fetchTree(): Promise<any> {
  if (!treeRequest) {
    treeRequest = fetch(`${API_BASE}/files`).then(r => r.json()).finally(() => { treeRequest = null; });
  }
  return treeRequest;
}

export function useFileTree({
  storyTree, setStoryTree, setExpandedKeys, setLoadedModels,
  setConfirmedModel, onModelSelect, setCenterTab, t, projectId, compositionOf,
}: UseFileTreeParams) {
  const [treeLoading, setTreeLoading] = useState(false);
  const [selectedKey, setSelectedKey] = useState<string | null>(() => routeFor(projectId)?.key ?? readSP(projectId)?.selectedKey ?? null);
  const [runningModelKey, setRunningModelKey] = useState<string | null>(null);

  const loadFileTree = async () => {
    setTreeLoading(true);
    try {
      const result = await fetchTree();
      if (result.success) {
        const convert = (items: any[]): DataNode[] => items.map(item => {
          const titleStr = item.type === 'file' ? item.title.replace(/\.ya?ml$/, '') : item.title;
          if (item.type === 'folder' && item.children?.length === 1) {
            const child = item.children[0];
            if (child.type === 'file' && (child.title === 'model.yaml' || child.title === 'model.yml')) {
              return {
                key: child.key, isLeaf: true, ...child,
                title: item.title, titleStr: item.title,
              };
            }
          }
          return {
            title: item.type === 'file' ? titleStr : item.title,
            key: item.key,
            isLeaf: item.type === 'file',
            children: item.children ? convert(item.children) : undefined,
            titleStr,
          };
        });
        const modelsNode = result.data.find((n: any) => n.key === 'models');
        if (modelsNode?.children) {
          setStoryTree(convert(modelsNode.children));
        }
      }
    } catch (e: any) {
      message.error(`${t('sim.msg.load_failed')}: ${e.message}`);
    } finally {
      setTreeLoading(false);
    }
  };

  // A composition is built and resolved by the backend from the members and sources the project holds. When the
  // members declare a variable with different types it still opens, with no variables, so the conflict can be shown;
  // it cannot be run.
  const loadComposition = async (key: string, opts: { preserveTab?: boolean }): Promise<ModelFile | null> => {
    const comp = compositionOf();
    if (!comp || compositionKey(comp.members) !== key) return null;
    setTreeLoading(true);
    try {
      const r = await fetch(`${API_BASE}/composition`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ members: comp.members, sources: comp.sources }),
      });
      const d = await r.json();
      if (!r.ok) { message.error(`${t('sim.msg.load_failed')}: ${d?.detail ?? r.status}`); return null; }
      const info: CompositionInfo = {
        members: comp.members, sources: comp.sources,
        taken: d.sources, blocks: d.blocks,
        sharedWrites: d.conflicts?.shared_writes ?? [], typeMismatch: d.conflicts?.type_mismatch ?? [],
        yamlText: d.yaml_text ?? '', blocked: !d.success, error: d.error,
      };
      const raw = d.raw;
      const resolved = d.resolved ?? { metadata: {}, variables: {}, equations: {}, simulation: raw.simulation, optimization: {} };
      const title = t('sim.combo.title', { names: comp.members.map(memberName).join(' + ') });
      const content = { ...raw, ...resolved, metadata: { ...raw.metadata, ...resolved.metadata, name: title } };
      const model: ModelFile = {
        key, title, path: key, content, rawContent: raw, metadata: content.metadata,
        variables: content.variables, equations: content.equations, simulation: content.simulation,
        optimization: content.optimization, imports: raw.imports, provenance: content.provenance,
        validated: undefined, validationErrors: [], composition: info,
      };
      setLoadedModels(prev => ({ ...prev, [key]: model }));
      setConfirmedModel(model);
      onModelSelect(model);
      if (!opts.preserveTab) setCenterTab('intro');
      return model;
    } catch (e: any) {
      message.error(`${t('sim.msg.load_failed')}: ${e.message}`);
      return null;
    } finally {
      setTreeLoading(false);
    }
  };

  const loadFileContent = async (filePath: string, opts: { preserveTab?: boolean } = {}): Promise<ModelFile | null> => {
    if (isCompositionKey(filePath)) return loadComposition(filePath, opts);
    setTreeLoading(true);
    try {
      const cleanPath = filePath.replace(/^models\//, '');
      // folder/modelName are derived from the request path itself (the server echoes path back
      // unchanged), so there's no need to wait for the first request to return before deriving
      // them — the two requests can be fired concurrently instead of serially waiting on the
      // first round trip to finish.
      const folder = cleanPath.includes('/') ? cleanPath.substring(0, cleanPath.lastIndexOf('/')) : undefined;
      const modelName = cleanPath.split('/').pop()?.replace(/\.ya?ml$/i, '') || 'unknown';
      const qs = folder ? `?folder=${encodeURIComponent(folder)}` : '';

      const [fileResult, resolvedRes] = await Promise.all([
        fetch(`${API_BASE}/file/${cleanPath}`).then(r => r.json()),
        fetch(`${API_BASE}/models/${encodeURIComponent(modelName)}${qs}`)
          .then(async r => ({ ok: r.ok, body: await r.json() }))
          .catch(e => { console.warn('Resolved model load failed, using raw YAML', e); return null; }),
      ]);

      if (!fileResult.success) { message.error(`${t('sim.msg.read_failed')}: ${fileResult.error}`); return null; }
      const { content } = fileResult.data;
      let resolvedContent = content;
      if (resolvedRes?.ok && resolvedRes.body?.success && resolvedRes.body.data) {
        resolvedContent = {
          ...content,
          ...resolvedRes.body.data,
          metadata: { ...content.metadata, ...resolvedRes.body.data.metadata },
        };
      } else if (resolvedRes && !resolvedRes.ok) {
        console.warn('Model resolution failed:', resolvedRes.body?.detail || 'unknown error');
      }
      const model: ModelFile = {
        key: filePath, title: resolvedContent.metadata?.name || modelName,
        path: filePath, type: resolvedContent.type, category: resolvedContent.category,
        content: resolvedContent, rawContent: content, metadata: resolvedContent.metadata, variables: resolvedContent.variables,
        equations: resolvedContent.equations, simulation: resolvedContent.simulation,
        optimization: resolvedContent.optimization, imports: resolvedContent.imports,
        provenance: resolvedContent.provenance,
        folder,
        validated: undefined, validationErrors: [],
      };
      setLoadedModels(prev => ({ ...prev, [filePath]: model }));
      setConfirmedModel(model);
      onModelSelect(model);
      if (!opts.preserveTab) setCenterTab('intro');
      return model;
    } catch (e: any) {
      message.error(`${t('sim.msg.load_failed')}: ${e.message}`);
      return null;
    } finally {
      setTreeLoading(false);
    }
  };

  const handleSelect = (keys: React.Key[]) => {
    if (!keys.length) return;
    const key = keys[0] as string;
    if (!key.endsWith('.yaml') && !key.endsWith('.yml')) return;
    if (key === selectedKey) return;
    setSelectedKey(key);
    loadFileContent(key, { preserveTab: true });
  };

  const toggleTreeNode = (key: React.Key) => {
    setExpandedKeys(prev => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return [...next];
    });
  };

  const handleTreeNodeClick = (_event: React.MouseEvent, node: DataNode) => {
    if (!node.isLeaf) toggleTreeNode(node.key);
  };

  const countLeaves = (nodes: DataNode[]): number => {
    let n = 0;
    nodes.forEach(node => { if (node.isLeaf) n++; else if (node.children) n += countLeaves(node.children); });
    return n;
  };
  const total = countLeaves(storyTree);

  return {
    treeLoading, selectedKey, setSelectedKey, runningModelKey, setRunningModelKey,
    loadFileTree, loadFileContent, handleSelect, handleTreeNodeClick,
    total,
  };
}
