// gui/src/components/Simulator/useCore.ts
// The core of the simulator workbench: what every view needs and none should own alone (ADR 0163).
//
//   model library    the file tree, the selected model, the model editor's files and dialogs
//   ui               theme, language, font size
//   run settings     the settings of a run that simulation and optimization share (dates, steps, Monte Carlo)
//   session          the saved session of a model, written as one record from the slices the modules report
//   runtime          the lock that lets one job run at a time, and the way to stop the others
//   nav              which view is open and how to switch, the pages the project shows and the page beside
//   events           a small bus, so a module can react to something without knowing who caused it
//   modules          the exports of the modules, by view id (filled by useModules in the order of the views)
//
// State and logic that belong to one view are not here: they are in that view's module.

import { useState, useEffect, useRef, useMemo } from 'react';
import type { SimulatorProps, SimulationState, ModelSession } from '../../types';
import { useI18n } from '../../core/i18n';
import { usePlugins } from '../plugins/usePlugins';
import { getC } from '../../core/theme';
import { API_BASE, readSP } from '../sim_tab/simUtils';
import { useSession, readMS } from '../sim_tab/useSession';
import { routeFor } from '../../core/projectStore';
import { useFileTree } from './useFileTree';
import { useBuilderState } from './useBuilderState';
import { useCorePersistedUI } from './useCorePersistedUI';
import { routeTabToCenterTab, type CenterTab } from '../../core/urlRoute';
import { DEFAULT_RAIL_PAGES } from '../views/registry';
import { setProjectJob, useRunningJobs, blockingJobs, type JobKind, type JobLimits } from '../../core/runningJobs';
import { useComposition } from './useComposition';
import {
  compositionKey, isCompositionKey, membersOfKey, recentKey, withRecent, NO_CHAIN, type Composition, type PickChain, type Recent,
  type Sources,
} from '../../core/composition';

type Handler = (payload?: any) => void;

export function useCore({
  selectedModel, state, setState,
  isDarkMode,
  storyTree, setStoryTree,
  expandedKeys, setExpandedKeys,
  storyViewMode, setStoryViewMode,
  storyFilter, setStoryFilter,
  loadedModels, setLoadedModels,
  setConfirmedModel, onModelSelect,
  simMode: mode, onSimModeChange: setMode,
  fontSize, projectId, focused,
}: SimulatorProps) {
  const { t, language } = useI18n();
  const c = getC(isDarkMode);
  const bundlePlugins = usePlugins();
  // the main page is kept with the project: a link names it, else the page the project last showed
  const [pluginViewId, setPluginViewId] = useState<string | null>(() => routeFor(projectId)
    ? routeFor(projectId)!.plugin
    : readSP(projectId)?.mainPlugin ?? null);
  const pluginView = bundlePlugins.find(p => p.id === pluginViewId) ?? null;
  const SECTION_H = 26;

  // ── events ──────────────────────────────────────────────────────────────────
  // 'session:reset'  the saved session of the selected model was thrown away (the model was reloaded from its file)
  // 'model:reload'   the user asked for the model as the file has it, no results
  const listeners = useRef(new Map<string, Set<Handler>>());
  const events = useMemo(() => ({
    on(name: string, fn: Handler) {
      if (!listeners.current.has(name)) listeners.current.set(name, new Set());
      listeners.current.get(name)!.add(fn);
      return () => { listeners.current.get(name)?.delete(fn); };
    },
    emit(name: string, payload?: any) {
      listeners.current.get(name)?.forEach(fn => fn(payload));
    },
  }), []);

  // ── SCS mode ─────────────────────────────────────────────────────────────────
  const [scsMode, setScsMode] = useState(false);
  // on the online demo, the runs this browser window may have going at once across its projects (ADR 0177)
  const [jobLimits, setJobLimits] = useState<JobLimits | null>(null);
  useEffect(() => {
    fetch(`${API_BASE}/config`).then(r => r.json()).then(d => {
      setScsMode(!!d.scs_mode);
      const b = d.browser_jobs;
      if (d.scs_mode && b && Number.isFinite(b.total) && Number.isFinite(b.optimization)) setJobLimits({ total: b.total, optimization: b.optimization });
    }).catch(() => {});
  }, []);

  // ── auto-save results to local output/ (non-SCS only; mirrors CLI default behavior) ──
  const AUTO_SAVE_LOCAL_KEY = 'lm_sim_auto_save_local';
  const [autoSaveLocal, setAutoSaveLocal] = useState(
    () => localStorage.getItem(AUTO_SAVE_LOCAL_KEY) === 'true'
  );
  useEffect(() => {
    localStorage.setItem(AUTO_SAVE_LOCAL_KEY, String(autoSaveLocal));
  }, [autoSaveLocal]);

  // ── navigation ───────────────────────────────────────────────────────────────
  const initialLink = routeFor(projectId);
  // One page at first: a link names its page, a project shows the page it showed last, and a new project opens on its
  // overview when it has a model and on the model library, where a model is chosen, when it has none (ADR 0173).
  const [savedPages] = useState(() => readSP(projectId));
  const [centerTab, setCenterTab] = useState<CenterTab>(() => initialLink
    ? routeTabToCenterTab(initialLink.tab)
    : (savedPages?.mainTab as CenterTab | undefined) ?? (savedPages?.selectedKey ? 'intro' : 'library'));
  const switchCenterTab = (tab: string) => {
    if (tab === 'plot' || tab === 'setup' || tab === 'simulation') {
      setCenterTab('simulation');
    } else if (tab === 'opt' || tab === 'optimization') {
      setCenterTab('optimization');
    } else {
      setCenterTab('intro');
    }
  };

  // ── pages of the project ─────────────────────────────────────────────────────
  // Each project lists the views and plugins on its rail, in order, starting with the default ones, and adds the
  // others from the plugin library (ADR 0173). The main page is centerTab or the open plugin. A second page beside it,
  // a view id or a plugin id on its left or right, is shown only when the user opens one.
  const [railPages, setRailPages] = useState<string[]>(() => savedPages?.railPages ?? DEFAULT_RAIL_PAGES);
  const [sidePage, setSidePage] = useState<string | null>(() => savedPages?.sidePage ?? null);
  const [sideShare, setSideShare] = useState<number>(() => savedPages?.sideShare ?? 0.5);
  const [sideAt, setSideAt] = useState<'left' | 'right'>(() => savedPages?.sideAt ?? 'right');

  // ── models selected together (ADR 0174) ─────────────────────────────────────
  // The members of the project's composition in import order, the member each block of settings comes from, and
  // whether the library shows a checkbox on every model. A composition link names its members and sources.
  const linkedComposition = routeFor(projectId)?.composition ?? null;
  const [members, setMembers] = useState<string[]>(() => linkedComposition?.members ?? savedPages?.members ?? []);
  const [sources, setSources] = useState<Sources>(() => linkedComposition?.sources ?? savedPages?.sources ?? {});
  const [pickMany, setPickMany] = useState<boolean>(() => savedPages?.pickMany ?? false);
  const compositionRef = useRef<Composition | null>(null);
  compositionRef.current = members.length >= 2 ? { members, sources } : null;

  // ── model library ────────────────────────────────────────────────────────────
  const {
    treeLoading, selectedKey, setSelectedKey, runningModelKey, setRunningModelKey,
    loadFileTree, loadFileContent, handleSelect, handleTreeNodeClick,
    total,
  } = useFileTree({
    storyTree, setStoryTree, setExpandedKeys, setLoadedModels,
    setConfirmedModel, onModelSelect, setCenterTab, t, projectId,
    compositionOf: () => compositionRef.current,
  });

  // ── left panel sections, shared by the setup columns of simulation and optimization ──
  const [openSections, setOpenSections] = useState<Set<string>>(() => new Set(readSP(projectId)?.openSections || ['inputs', 'opt']));
  const [introOpen, setIntroOpen] = useState<Set<string>>(new Set(['meta', 'variables', 'equations', 'refs']));
  const [sectionWeights] = useState<Record<string, number>>(() => readSP(projectId)?.sectionWeights || { scene: 2, inputs: 1, vars: 1, equations: 1, opt: 1 });

  // ── session ──────────────────────────────────────────────────────────────────
  const { modelSessionsRef, sessionReadyRef, persistSession, clearSession } = useSession(projectId);
  const sessionEditedRef = useRef(false);
  // The selection being made one model at a time (core/composition.ts); editing or running what is open uses it, and
  // the next click with Ctrl or Shift starts a new one.
  const pickChain = useRef<PickChain>({ ...NO_CHAIN });
  const markEdited = () => { sessionEditedRef.current = true; pickChain.current.open = false; };
  // Each module that keeps something per model registers a getter for its slice. A save asks every getter,
  // so the record in storage is always complete, whichever module changed.
  const sliceGetters = useRef(new Map<string, () => Partial<ModelSession>>());
  const session = {
    modelSessionsRef,
    readyRef: sessionReadyRef,
    editedRef: sessionEditedRef,
    markEdited,
    clear: clearSession,
    register: (id: string, getter: () => Partial<ModelSession>) => { sliceGetters.current.set(id, getter); },
    save: () => {
      if (!selectedKey || !sessionReadyRef.current) return;
      const merged: Partial<ModelSession> = {};
      sliceGetters.current.forEach(get => Object.assign(merged, get()));
      persistSession(selectedKey, { ...merged, userEdited: sessionEditedRef.current } as ModelSession);
    },
  };

  // ── run settings shared by simulation and optimization ───────────────────────
  const set = <K extends keyof SimulationState>(key: K, val: SimulationState[K]) =>
    setState(prev => ({ ...prev, [key]: val }));
  // Same as `set`, but also marks the session dirty: for user-driven changes, not for a restore on load.
  const setEdited = <K extends keyof SimulationState>(key: K, val: SimulationState[K]) => {
    markEdited();
    set(key, val);
  };

  // A model is selected: its input and state variables are the starting point of the run settings.
  useEffect(() => {
    if (!selectedModel?.content?.variables) return;
    const inputs: Record<string, number> = {};
    const states: Record<string, number> = {};
    Object.entries(selectedModel.content.variables).forEach(([name, data]: [string, any]) => {
      if (data.type === 'input') inputs[name] = data.value;
      else if (data.type === 'state') states[name] = data.value;
    });
    set('inputParams', inputs);
    set('stateVariables', states);
  }, [selectedModel]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── facts about the selected model ───────────────────────────────────────────
  const variablesOf = (type: string) => selectedModel?.content?.variables
    ? Object.entries(selectedModel.content.variables)
        .filter(([, d]: [string, any]) => d.type === type)
        .map(([name, d]: [string, any]) => ({ name, ...d }))
    : [];
  const inputVars = variablesOf('input');
  const stateVars = variablesOf('state');
  const allVarNames = [...inputVars.map(v => v.name), ...stateVars.map(v => v.name)];
  const equations: Record<string, any> = selectedModel?.content?.equations || {};
  const provenance = selectedModel?.content?.provenance || selectedModel?.provenance || {};
  const sessionKeys = new Set(
    Object.entries(readMS(projectId))
      .filter(([, s]) => !!(s as any)?.userEdited)
      .map(([k]) => k)
  );

  // ── model editor (dialogs, session models, reload) ───────────────────────────
  const importFileRef = useRef<HTMLInputElement>(null);
  const builderUploadRef = useRef<HTMLInputElement>(null);
  const {
    sessionModels,
    builderAutoEditKey, splittable,
    newFileDialogOpen, setNewFileDialogOpen, newFilePath, setNewFilePath,
    creatingFile, splitting,
    handleBuilderSessionUpdate,
    handleSplit, handleCreateFile, handleBuilderUpload, handleImportFile,
    reloadFromYAML, navigateToRunning, runningModelTitle,
    selectSessionModel, clearSessionModel,
  } = useBuilderState({
    scsMode, centerTab, setCenterTab, showEditor: () => { setPluginViewId(null); setCenterTab('builder'); },
    selectedKey, setSelectedKey, runningModelKey, loadedModels,
    setConfirmedModel, onModelSelect, loadFileTree, loadFileContent,
    clearSession, sessionReadyRef, sessionEditedRef,
    onSessionReset: () => events.emit('session:reset'),
    importFileRef, builderUploadRef, t,
  });
  // Reload means the model as the file has it and no results, so the modules clear their results first.
  const reloadModel = () => { events.emit('model:reload'); reloadFromYAML(); };

  const composition = useComposition({
    members, setMembers, sources, setSources, compositionRef, selectedKey, setSelectedKey, loadFileContent,
    sessions: modelSessionsRef, persistSession, reloadModel, chain: pickChain, t,
  });

  // ── the models and compositions the project opened, the last first ──────────
  // The model picker lists them. A project of 2.0.x kept none; it starts from the models it has a session for.
  // A selection made one model at a time is one entry: each step replaces the entry of the step before, so clicking A
  // and then B and C with Ctrl leaves A + B + C alone, not A and A + B. Once a setting is edited, a run started or the
  // member a block comes from chosen on the selection, it is used, and the next step leaves it and makes an entry of its own. An entry that was in the
  // history before the selection began is never replaced.
  const [history, setHistory] = useState<Recent[]>(() => savedPages?.history
    ?? Object.keys(readMS(projectId)).filter(k => !k.startsWith('session/')).map(k => ({ members: membersOfKey(k), sources: {} })));
  const historyRef = useRef(history);
  historyRef.current = history;
  useEffect(() => {
    if (!selectedKey || selectedKey.startsWith('session/')) return;
    const entry: Recent | null = isCompositionKey(selectedKey)
      ? (members.length >= 2 && compositionKey(members) === selectedKey ? { members, sources } : null)
      : { members: [selectedKey], sources: {} };
    if (!entry) return;
    const chain = pickChain.current;
    const key = recentKey(entry);
    const replaces = chain.stepping && chain.open && chain.key !== key ? chain.key : null;
    const made = key === chain.key || !historyRef.current.some(r => recentKey(r) === key);
    // a new entry starts open; the same entry again, its sources changed, stays as it was
    pickChain.current = { stepping: false, open: key === chain.key ? chain.open : true, key: made ? key : null };
    setHistory(h => withRecent(h, entry, replaces));
  }, [selectedKey, members, sources]);
  // an entry the user takes out of the history
  const forgetRecent = (key: string) => setHistory(h => h.filter(r => recentKey(r) !== key));

  // ── runtime: one job at a time ───────────────────────────────────────────────
  const stoppers = useRef(new Map<string, () => void>());
  const isOtherRunning = scsMode && !!runningModelKey && runningModelKey !== selectedKey;
  const otherRunningTip = isOtherRunning ? t('sim.msg.other_running_tip', { name: runningModelTitle || '' }) : undefined;
  // The job of this project is written to the list of the window, which the other projects read; a project closed
  // takes its job out. While the window is at its limit, the tip says which runs hold it.
  const windowJobs = useRunningJobs();
  const setRunning = (kind: JobKind) => (key: string | null) => {
    setRunningModelKey(key);
    setProjectJob(projectId, key ? { kind, title: selectedModel?.title ?? key.split('/').pop() ?? key } : null);
  };
  useEffect(() => () => setProjectJob(projectId, null), [projectId]);
  const limitTip = (kind: JobKind) => {
    const held = blockingJobs(windowJobs, projectId, kind, jobLimits);
    if (!held.length) return undefined;
    const names = held.map(j => j.title).join(t('common.list_sep'));
    // the list holds every other run when the window is at its total, else the optimizations at theirs
    const atTotal = held.length >= (jobLimits?.total ?? 0);
    return t(atTotal ? 'sim.msg.window_job_limit' : 'sim.msg.window_opt_limit', { n: held.length, names });
  };
  const runtime = {
    runningModelKey,
    setRunning,
    isOtherRunning,
    otherRunningTip,
    // why a run of this kind cannot start now, because other projects of the window hold the limit
    simLimitTip: limitTip('simulation'),
    optLimitTip: limitTip('optimization'),
    // a module says how its job is stopped; starting a job stops the ones the other modules registered
    onStop: (id: string, fn: () => void) => { stoppers.current.set(id, fn); },
    stopOthers: (selfId: string) => { stoppers.current.forEach((fn, id) => { if (id !== selfId) fn(); }); },
  };

  // ── persisted UI of the core: tree, selected model, layout ───────────────────
  useCorePersistedUI({
    storyTree, setExpandedKeys, expandedKeys, loadFileTree, loadFileContent,
    selectedKey, sessionReadyRef, sessionEditedRef,
    mode, openSections, sectionWeights, railPages, sidePage, sideShare, sideAt, members, sources, pickMany, projectId,
    mainTab: centerTab, mainPlugin: pluginViewId, history,
  });

  // filled by useModules, one entry per view that has a module, in the order of the views
  const modules: Record<string, any> = {};

  return {
    // the project
    projectId, focused,
    // identity and ui
    selectedModel, isDarkMode, fontSize, t, language, c, scsMode, SECTION_H,
    autoSaveLocal, setAutoSaveLocal,
    openSections, setOpenSections, introOpen, setIntroOpen,
    // run settings
    state, setState, set, setEdited,
    // facts about the model
    inputVars, stateVars, allVarNames, equations, provenance, sessionKeys,
    // session, runtime, events, modules
    session, runtime, events, modules,
    // navigation
    mode, setMode, centerTab, setCenterTab, switchCenterTab,
    pluginViewId, setPluginViewId, pluginView, bundlePlugins,
    composition, members, sources, pickMany, setPickMany, history, forgetRecent,
    railPages, setRailPages, sidePage, setSidePage, sideShare, setSideShare, sideAt, setSideAt,
    // model library
    storyTree, setStoryTree, expandedKeys, setExpandedKeys, storyViewMode, setStoryViewMode,
    storyFilter, setStoryFilter, loadedModels, setLoadedModels, setConfirmedModel, onModelSelect,
    treeLoading, selectedKey, setSelectedKey, loadFileTree, loadFileContent,
    handleSelect, handleTreeNodeClick, total,
    runningModelKey, runningModelTitle, navigateToRunning,
    // model editor
    importFileRef, builderUploadRef, sessionModels,
    builderAutoEditKey, splittable,
    newFileDialogOpen, setNewFileDialogOpen, newFilePath, setNewFilePath,
    creatingFile, splitting,
    handleBuilderSessionUpdate,
    handleSplit, handleCreateFile, handleBuilderUpload, handleImportFile,
    reloadFromYAML, reloadModel, selectSessionModel, clearSessionModel,
  };
}

export type Core = ReturnType<typeof useCore>;
