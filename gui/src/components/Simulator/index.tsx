// gui/src/components/Simulator/index.tsx
// The shell of one project: view rail, the main page and the page beside it, and the dialogs. The model library is a
// page like the others (views/LibraryView.tsx); the shell holds what it shows, see libraryContext.ts. The views
// themselves are registered in views/registry.ts; each brings its own module, and all of them work on the core
// (useCore.ts), see ADR 0163. A page is a view or a bundle plugin; the project chooses which pages its rail shows and
// may show a second page beside the main one (ADR 0170).

import React, { useState, useMemo, useRef, useCallback, useEffect } from 'react';
import { Input, Modal, Tooltip } from 'antd';
import { CloseOutlined, SwapOutlined, PicLeftOutlined, PicRightOutlined } from '@ant-design/icons';
import type { SimulatorProps } from '../../types';
import ViewRail from '../plugins/ViewRail';
import PluginHost from '../plugins/PluginHost';
import type { SimModelTreeProps } from '../sim_tab/SimModelTree';
import { ModelLibraryContext } from './libraryContext';
import { useUrlSync } from './useUrlSync';
import type { CenterTab } from '../../core/urlRoute';
import { useCore } from './useCore';
import { useModules, useSessionGate } from '../views/moduleHooks';
import { getView, railViews, DEFAULT_RAIL_PAGES } from '../views/registry';

const Simulator: React.FC<SimulatorProps> = (props) => {
  const core = useCore(props);
  useModules(core);
  useSessionGate(core);
  const {
    reloadModel, pluginView, builderOpen, storyTree, selectedKey, setSelectedKey, centerTab, setCenterTab,
    setMode, loadFileContent, pluginViewId, setPluginViewId, bundlePlugins, setExpandedKeys, expandedKeys,
    importFileRef, handleImportFile, builderUploadRef, handleBuilderUpload,
    SECTION_H, storyFilter, setStoryFilter, storyViewMode, setStoryViewMode, treeLoading, total,
    isDarkMode, c, t, handleSelect, handleTreeNodeClick, runningModelKey, runningModelTitle,
    navigateToRunning, builderCheckedFiles, toggleBuilderFile, openBuilder, setNewFileDialogOpen,
    setMergeDialogOpen, handleSplit, splitting, scsMode, sessionKeys, sessionModels, selectSessionModel,
    clearSessionModel, closeBuilder, selectedModel, language,
    mergeDialogOpen, merging, handleMerge, mergeOutPath, setMergeOutPath, newFileDialogOpen, creatingFile,
    handleCreateFile, setNewFilePath, newFilePath,
    railPages, setRailPages, sidePage, setSidePage, sideShare, setSideShare, sideAt, setSideAt,
  } = core;

  // ── pages: the main one and the one beside it ─────────────────────────────────
  // The main page is the open plugin or else centerTab. The page beside is a view or a plugin, never the model editor.
  // While the editor is open the model library is beside it, because the files the editor works on are ticked there;
  // the page the project keeps beside comes back when the editor closes.
  const mainPage = pluginView?.id ?? centerTab;
  const side = builderOpen ? 'library' : sidePage;
  const sidePlugin = side ? bundlePlugins.find(p => p.id === side) ?? null : null;
  const sideView = side && !sidePlugin && side !== 'builder' ? getView(side) : undefined;
  const showSide = side !== null && side !== mainPage && (!!sidePlugin || !!sideView?.component);
  // a plugin named beside that the backend no longer lists is let go once the list is known
  useEffect(() => {
    if (sidePage && bundlePlugins.length > 0 && !sidePlugin && !getView(sidePage)) setSidePage(null);
  }, [sidePage, sidePlugin, bundlePlugins.length, setSidePage]);
  // a view shown beside is not drawn a second time under a plugin on the main page
  const ActiveView = pluginView && showSide && side === centerTab ? undefined : getView(centerTab)?.component;

  const showMain = useCallback((id: string) => {
    if (bundlePlugins.some(p => p.id === id)) { setPluginViewId(id); return; }
    setPluginViewId(null);
    if (id === 'builder') { if (!builderOpen) openBuilder(); return; }
    setCenterTab(id as CenterTab);
    if (id === 'simulation') setMode('sim');
    if (id === 'optimization') setMode('opt');
  }, [bundlePlugins, builderOpen, openBuilder, setPluginViewId, setCenterTab, setMode]);
  // choosing the page shown beside makes it the main page, and the main page goes beside
  const selectPage = useCallback((id: string) => {
    if (id === sidePage && !builderOpen) setSidePage(mainPage === 'builder' ? null : mainPage);
    showMain(id);
  }, [sidePage, builderOpen, mainPage, showMain, setSidePage]);
  const openBeside = useCallback((id: string) => {
    if (id !== 'builder' && id !== mainPage) setSidePage(id);
  }, [mainPage, setSidePage]);
  // A page that is open is on the rail: a deep link, the editor opened from the library or a plugin that opens
  // another one may show a page the project had not added, and its button is added then.
  useEffect(() => {
    const isPage = (id: string | null): id is string => !!id && (bundlePlugins.some(p => p.id === id) || !!getView(id)?.icon);
    const missing = [mainPage, sidePage].filter(isPage).filter(id => !railPages.includes(id));
    if (missing.length) setRailPages([...railPages, ...new Set(missing)]);
  }, [mainPage, sidePage, railPages, bundlePlugins, setRailPages]);
  // Removing a page from the rail closes it. The main page gives way to the next page on the rail that is not beside,
  // and the last page on the rail stays.
  const removePage = useCallback((id: string) => {
    const rest = railPages.filter(p => p !== id);
    if (rest.length === 0) return;
    if (id === sidePage) setSidePage(null);
    if (id === mainPage) {
      const next = rest.find(p => p !== sidePage) ?? rest[0];
      if (next === sidePage) setSidePage(null);
      showMain(next);
    }
    setRailPages(rest);
  }, [railPages, sidePage, mainPage, showMain, setSidePage, setRailPages]);
  const swapPages = useCallback(() => {
    if (!sidePage) return;
    const next = mainPage;
    showMain(sidePage);
    setSidePage(next);
  }, [sidePage, mainPage, showMain, setSidePage]);

  // the line between the two pages is dragged to share the width; a cover keeps the iframes from taking the pointer
  const pagesRef = useRef<HTMLDivElement>(null);
  const [sharing, setSharing] = useState(false);
  const startShareDrag = (e: React.MouseEvent) => {
    e.preventDefault();
    const box = pagesRef.current?.getBoundingClientRect();
    if (!box) return;
    setSharing(true);
    const onMove = (ev: MouseEvent) => {
      const share = sideAt === 'left' ? (ev.clientX - box.left) / box.width : (box.right - ev.clientX) / box.width;
      setSideShare(Math.min(0.8, Math.max(0.2, share)));
    };
    const onUp = () => { setSharing(false); document.removeEventListener('mousemove', onMove); document.removeEventListener('mouseup', onUp); };
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup', onUp);
  };


  // ── render ────────────────────────────────────────────────────────────────────
  // ── multi-select for plugins that ask for it (ui.model_selection: multi) ──────
  const [multiChecked, setMultiChecked] = useState<string[]>([]);
  // the tree shows checkboxes while a plugin that asked for several models is on either page; the address bar
  // carries the ticked models only for the main page
  const mainMulti = pluginView?.modelSelection === 'multi' && !builderOpen;
  const multiSelectMode = mainMulti || (showSide && sidePlugin?.modelSelection === 'multi');
  // every model leaf of the tree by key, for the plugin that asked for several models
  const modelLeaves = useMemo(() => {
    const leaves = new Map<string, { key: string; title: string; path: string }>();
    const walk = (nodes: any[]) => nodes.forEach(n => {
      if (n.isLeaf) leaves.set(String(n.key), { key: String(n.key), title: n.titleStr || String(n.title), path: String(n.key) });
      if (n.children?.length) walk(n.children);
    });
    walk(storyTree);
    return leaves;
  }, [storyTree]);
  const checkedModels = useMemo(() => {
    if (!multiSelectMode) return [];
    return multiChecked.map(k => modelLeaves.get(k)).filter((m): m is { key: string; title: string; path: string } => !!m);
  }, [multiSelectMode, multiChecked, modelLeaves]);
  // A multi-select plugin may ask for models by path, with or without the file suffix.
  const setCheckedByPaths = useCallback((paths: string[]) => {
    if (!multiSelectMode) return;
    const keys: string[] = [];
    paths.forEach(p => {
      const key = [p, `${p}.yaml`, `${p}.yml`].find(k => modelLeaves.has(k));
      if (key && !keys.includes(key)) keys.push(key);
    });
    setMultiChecked(keys);
  }, [multiSelectMode, modelLeaves]);
  const checkedPaths = useMemo(() => (mainMulti ? checkedModels.map(m => m.path) : []), [mainMulti, checkedModels]);
  useUrlSync({
    selectedKey, setSelectedKey, centerTab, setCenterTab, setMode, loadFileContent,
    pluginViewId, setPluginViewId, knownPluginIds: bundlePlugins.map(p => p.id),
    checkedPaths, applyCheckedPaths: setCheckedByPaths,
    canApplyChecked: mainMulti && modelLeaves.size > 0,
    paused: builderOpen || !core.focused,
    projectId: core.projectId,
  });

  // A plugin may ask the tree to show only some models, for example the models found for an organ.
  const [pluginFilter, setPluginFilter] = useState<{ keys: Set<string>; label: string } | null>(null);
  const expandedBeforeFilter = useRef<React.Key[] | null>(null);
  const displayTree = useMemo(() => {
    if (!pluginFilter) return storyTree;
    const prune = (nodes: any[]): any[] => nodes.flatMap(n => {
      if (n.isLeaf) return pluginFilter.keys.has(String(n.key)) ? [n] : [];
      const kids = prune(n.children || []);
      return kids.length ? [{ ...n, children: kids }] : [];
    });
    return prune(storyTree);
  }, [storyTree, pluginFilter]);
  const clearPluginFilter = useCallback(() => {
    setPluginFilter(null);
    if (expandedBeforeFilter.current) setExpandedKeys(expandedBeforeFilter.current);
    expandedBeforeFilter.current = null;
  }, [setExpandedKeys]);
  const filterByPaths = useCallback((paths: string[] | null, label: string) => {
    if (!paths) { clearPluginFilter(); return; }
    const keys = new Set<string>();
    paths.forEach(p => { const key = [p, `${p}.yaml`, `${p}.yml`].find(k => modelLeaves.has(k)); if (key) keys.add(key); });
    // open every folder that still holds a model, and remember how the tree was before
    const folders: React.Key[] = [];
    const walk = (nodes: any[]): boolean => nodes.reduce((any, n) => {
      if (n.isLeaf) return any || keys.has(String(n.key));
      const has = walk(n.children || []);
      if (has) folders.push(n.key);
      return any || has;
    }, false);
    walk(storyTree);
    if (!expandedBeforeFilter.current) expandedBeforeFilter.current = expandedKeys;
    setExpandedKeys(folders);
    setPluginFilter({ keys, label });
  }, [clearPluginFilter, modelLeaves, storyTree, expandedKeys, setExpandedKeys]);
  const openPlugin = useCallback((id: string) => {
    if (bundlePlugins.some(p => p.id === id)) setPluginViewId(id);
  }, [bundlePlugins]);

  // what the model library page shows, wherever it is
  const libraryProps: SimModelTreeProps = {
    SECTION_H,
    storyTree: displayTree, storyFilter, setStoryFilter,
    filterLabel: pluginFilter?.label ?? null, filterCount: pluginFilter?.keys.size ?? 0, onClearFilter: clearPluginFilter,
    storyViewMode, setStoryViewMode, expandedKeys, setExpandedKeys,
    selectedKey, treeLoading, total, isDarkMode, c, t,
    loadFileContent, handleSelect, handleTreeNodeClick,
    runningModelKey, runningModelTitle, onNavigateToRunning: navigateToRunning,
    builderMode: builderOpen, builderCheckedFiles, onToggleBuilderFile: toggleBuilderFile, onOpenBuilder: openBuilder,
    onNewFile: () => setNewFileDialogOpen(true), onMergeFiles: () => setMergeDialogOpen(true),
    onSplitFile: handleSplit, splitting,
    onImportFile: () => importFileRef.current?.click(), onBuilderUpload: () => builderUploadRef.current?.click(),
    scsMode, sessionKeys, onReloadModel: reloadModel,
    multiSelectMode, multiCheckedKeys: multiChecked,
    onToggleMultiChecked: key => setMultiChecked(prev => prev.includes(key) ? prev.filter(k => k !== key) : [...prev, key]),
    onClearMultiChecked: () => setMultiChecked([]),
    sessionModels, onSelectSessionModel: selectSessionModel, onClearSessionModel: clearSessionModel,
  };

  return (
    <ModelLibraryContext.Provider value={libraryProps}>
    <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
      {/* Hidden file inputs */}
      <input ref={importFileRef} type="file" accept=".yaml,.yml" style={{ display: 'none' }} onChange={handleImportFile} />
      <input ref={builderUploadRef} type="file" accept=".yaml,.yml" style={{ display: 'none' }} onChange={handleBuilderUpload} />
      <div style={{ flex: 1, width: '100%', minWidth: 0, display: 'flex', overflow: 'hidden' }}>

        <ViewRail
          builtins={railViews().map(v => ({ key: v.id, label: t(v.labelKey), icon: v.icon, desc: v.descKey ? t(v.descKey) : '' }))}
          plugins={bundlePlugins}
          pages={railPages} onPagesChange={setRailPages} defaultPages={DEFAULT_RAIL_PAGES} onRemove={removePage}
          activeId={pluginView?.id ?? (builderOpen ? 'builder' : centerTab)}
          sideId={side}
          onSelectBuiltin={selectPage}
          onSelectPlugin={selectPage}
          onOpenBeside={openBeside}
          onCloseBeside={() => setSidePage(null)}
          builderOpen={builderOpen}
          builderCloseLabel={t('sim.builder.close_edit')}
          builderLockedTip={t('sim.builder.tab_locked')}
          onCloseBuilder={closeBuilder}
          labels={{
            library: t('sim.rail.library'), add: t('sim.rail.add'), added: t('sim.rail.added'), reset: t('sim.rail.reset'),
            openBeside: t('sim.rail.open_beside'), closeBeside: t('sim.rail.close_beside'), remove: t('sim.rail.remove'),
          }}
          groupLabel={g => { const key = `sim.rail.group.${g}`; const s = t(key); return s === key ? g : s; }}
          c={c}
        />

        <div ref={pagesRef} data-testid="page-area" data-side-at={sideAt} style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: sideAt === 'left' ? 'row-reverse' : 'row', overflow: 'hidden' }}>
          <div data-testid="page-main" style={{ flex: showSide ? 1 - sideShare : 1, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden', position: 'relative' }}>
            {/* A plugin view covers the whole main page; the view below stays mounted underneath */}
            {pluginView && (
              <PluginHost
                pluginId={pluginView.id}
                title={pluginView.title}
                selectedModel={selectedModel}
                checkedModels={mainMulti ? checkedModels : undefined}
                onSetModels={setCheckedByPaths}
                onFilterModels={filterByPaths}
                onOpenPlugin={openPlugin}
                isDarkMode={isDarkMode}
                language={language}
                c={c}
              />
            )}
            {ActiveView && <ActiveView core={core} />}
          </div>

          {showSide && (
            <>
              <div
                onMouseDown={startShareDrag}
                data-testid="page-gutter"
                style={{ width: 4, flexShrink: 0, cursor: 'col-resize', background: c.border }}
                onMouseEnter={e => { e.currentTarget.style.background = `${c.primary}55`; }}
                onMouseLeave={e => { e.currentTarget.style.background = c.border; }}
              />
              <div data-testid={`page-beside-${side}`} style={{ flex: sideShare, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
                <div style={{ height: 24, flexShrink: 0, display: 'flex', alignItems: 'center', gap: 4, padding: '0 4px 0 8px', background: c.panel, borderBottom: `1px solid ${c.border}`, fontSize: 12, color: c.textSec }}>
                  <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {sidePlugin ? sidePlugin.title : t(sideView!.labelKey)}
                  </span>
                  <Tooltip title={sideAt === 'left' ? t('sim.rail.to_right') : t('sim.rail.to_left')}>
                    <button data-testid="page-side-flip" aria-label={sideAt === 'left' ? t('sim.rail.to_right') : t('sim.rail.to_left')}
                      onClick={() => setSideAt(sideAt === 'left' ? 'right' : 'left')} style={besideBtn(c)}>
                      {sideAt === 'left' ? <PicRightOutlined /> : <PicLeftOutlined />}
                    </button>
                  </Tooltip>
                  {!builderOpen && <>
                  <Tooltip title={t('sim.rail.swap')}>
                    <button data-testid="page-swap" aria-label={t('sim.rail.swap')} onClick={swapPages} style={besideBtn(c)}><SwapOutlined /></button>
                  </Tooltip>
                  <Tooltip title={t('sim.rail.close_beside')}>
                    <button data-testid="page-beside-close" aria-label={t('sim.rail.close_beside')} onClick={() => setSidePage(null)} style={besideBtn(c)}><CloseOutlined /></button>
                  </Tooltip>
                  </>}
                </div>
                <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden', position: 'relative' }}>
                  {sidePlugin
                    ? <PluginHost
                        pluginId={sidePlugin.id}
                        title={sidePlugin.title}
                        selectedModel={selectedModel}
                        checkedModels={sidePlugin.modelSelection === 'multi' ? checkedModels : undefined}
                        onSetModels={setCheckedByPaths}
                        onFilterModels={filterByPaths}
                        onOpenPlugin={openPlugin}
                        isDarkMode={isDarkMode}
                        language={language}
                        c={c}
                      />
                    : React.createElement(sideView!.component, { core })}
                </div>
              </div>
            </>
          )}
          {sharing && <div style={{ position: 'fixed', inset: 0, zIndex: 1000, cursor: 'col-resize' }} />}
        </div>
      </div>

      {/* ── Merge dialog ── */}
      <Modal
        open={mergeDialogOpen}
        title={t('sim.modal.merge_title')}
        okText={t('sim.modal.merge_ok')}
        cancelText={t('sim.control.cancel')}
        confirmLoading={merging}
        onOk={handleMerge}
        onCancel={() => setMergeDialogOpen(false)}
      >
        <div style={{ marginBottom: 12, color: c.textSec }}>
          {t('sim.modal.merge_n_files', { n: builderCheckedFiles.length })}
          {builderCheckedFiles.map(f => (
            <div key={f} style={{ fontFamily: 'monospace', fontSize: 12, marginTop: 2, color: c.textMute }}>• {f}</div>
          ))}
        </div>
        {scsMode ? (
          <>
            <div style={{ marginBottom: 4, color: c.textSec, fontSize: 12 }}>{t('sim.modal.merge_path_scs')}</div>
            <Input
              value={mergeOutPath.replace(/^.*\//, '').replace(/\.ya?ml$/i, '')}
              onChange={e => setMergeOutPath(e.target.value)}
              placeholder="merged"
              style={{ fontFamily: 'monospace' }}
            />
          </>
        ) : (
          <>
            <div style={{ marginBottom: 4, color: c.textSec, fontSize: 12 }}>{t('sim.modal.merge_path')}</div>
            <Input
              value={mergeOutPath}
              onChange={e => setMergeOutPath(e.target.value)}
              placeholder="models/scenarios/merged.yaml"
              style={{ fontFamily: 'monospace' }}
            />
          </>
        )}
      </Modal>

      {/* ── New file dialog ── */}
      <Modal
        open={newFileDialogOpen}
        title={scsMode ? t('sim.modal.new_title_scs') : t('sim.modal.new_title')}
        okText={t('sim.modal.new_ok')}
        cancelText={t('sim.control.cancel')}
        confirmLoading={creatingFile}
        onOk={handleCreateFile}
        onCancel={() => { setNewFileDialogOpen(false); setNewFilePath(''); }}
      >
        <div style={{ marginBottom: 4, color: c.textSec, fontSize: 12 }}>
          {scsMode ? t('sim.modal.new_name_scs') : t('sim.modal.new_path')}
        </div>
        <Input
          value={newFilePath}
          onChange={e => setNewFilePath(e.target.value)}
          placeholder={scsMode ? 'my_model' : 'models/temp/my_model.yaml'}
          style={{ fontFamily: 'monospace' }}
          onPressEnter={handleCreateFile}
        />
      </Modal>

    </div>
    </ModelLibraryContext.Provider>
  );
};

const besideBtn = (c: { textMute: string }): React.CSSProperties => ({
  width: 20, height: 20, padding: 0, border: 'none', outline: 'none', cursor: 'pointer', borderRadius: 3,
  background: 'transparent', color: c.textMute, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11,
});

export default Simulator;
