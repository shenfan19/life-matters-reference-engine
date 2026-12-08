// gui/src/components/Workbench/Workbench.tsx
// The workbench of 2.0: projects as tabs, in panes that split side by side or one above the other (ADR 0169).
//
// A tab can be dragged within its tab bar to reorder it, onto another tab bar to move it, or onto a pane: the
// middle of the pane takes it as a tab, an edge splits the pane and puts the tab on that side. The line between two
// panes is dragged to resize them. A tab's menu renames, duplicates, saves to a file, splits and closes it.
//
// Every project stays mounted wherever its tab is: the projects are drawn in one layer over the panes and placed
// on the pane that shows them, so moving a tab or switching tabs never stops a running simulation and keeps every
// project as it was.

import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { App as AntdApp, Dropdown, Input, Tooltip } from 'antd';
import { CloseOutlined, FolderOpenOutlined, PlusOutlined } from '@ant-design/icons';
import type { MenuProps } from 'antd';
import ProjectView, { type ProjectReport } from './ProjectView';
import type { DataNode } from '../../types';
import { getC } from '../../core/theme';
import {
  activate, copyProjectStorage, dropProjectStorage, exportProject, findLeaf, importProject, insertTab, leafOfTab,
  leaves, loadWorkbench, newId, removeTab, saveWorkbench, setBootProject, setSizes, splitWithTab,
  type LeafPane, type Pane, type WorkbenchState,
} from '../../core/projectStore';

type Side = 'left' | 'right' | 'top' | 'bottom' | 'center';
interface Rect { left: number; top: number; width: number; height: number }

const TAB_MIME = 'application/x-lm-project-tab';
const TAB_BAR_H = 30;
// the share of a pane, from each edge, that splits it when a tab is dropped there
const EDGE = 0.25;
// the smallest share of a split a pane keeps while resizing
const MIN_SHARE = 0.08;

export interface FocusedStatus {
  modelTitle: string | null;
  running: boolean;
  progress: number;
}

interface Props {
  isDarkMode: boolean;
  fontSize: number;
  engineVersion: string;
  t: (key: string, params?: Record<string, string | number>) => string;
  onStatus: (focused: FocusedStatus | null, anyRunning: boolean) => void;
}

const Workbench: React.FC<Props> = ({ isDarkMode, fontSize, engineVersion, t, onStatus }) => {
  const c = getC(isDarkMode);
  const { modal, message } = AntdApp.useApp();
  const [wb, setWb] = useState<WorkbenchState>(() => {
    const s = loadWorkbench();
    setBootProject(findLeaf(s.layout, s.focus)?.active ?? null);
    return s;
  });
  useEffect(() => { saveWorkbench(wb); }, [wb]);

  const [storyTree, setStoryTree] = useState<DataNode[]>([]);
  const [reports, setReports] = useState<Record<string, ProjectReport>>({});
  const onReport = useCallback((pid: string, r: ProjectReport) => {
    setReports(prev => {
      const old = prev[pid];
      if (old && old.modelTitle === r.modelTitle && old.status === r.status && old.progress === r.progress) return prev;
      return { ...prev, [pid]: r };
    });
  }, []);

  const focusLeaf = findLeaf(wb.layout, wb.focus) ?? leaves(wb.layout)[0];
  const focusedPid = focusLeaf?.active ?? null;

  useEffect(() => {
    const r = focusedPid ? reports[focusedPid] : undefined;
    const anyRunning = Object.values(reports).some(x => x.status === 'running');
    onStatus(r ? { modelTitle: r.modelTitle, running: r.status === 'running', progress: r.progress } : null, anyRunning);
  }, [focusedPid, reports, onStatus]);

  // ── labels ──────────────────────────────────────────────────────────────────
  const labelOf = useCallback((pid: string) => {
    const p = wb.projects.find(x => x.id === pid);
    if (p?.name) return p.name;
    const title = reports[pid]?.modelTitle;
    if (title) return title;
    const untitled = wb.projects.filter(x => !x.name && !reports[x.id]?.modelTitle);
    const n = untitled.findIndex(x => x.id === pid) + 1;
    return untitled.length > 1 ? `${t('project.untitled')} ${n}` : t('project.untitled');
  }, [wb.projects, reports, t]);

  // ── layout changes ──────────────────────────────────────────────────────────
  const setFocus = useCallback((leafId: string) => {
    setWb(prev => prev.focus === leafId ? prev : { ...prev, focus: leafId });
  }, []);

  const showTab = (leafId: string, pid: string) => {
    setWb(prev => ({ ...prev, layout: activate(prev.layout, leafId, pid), focus: leafId }));
  };

  const addProject = (pid: string, name: string, leafId?: string, after?: string) => {
    setWb(prev => {
      const leaf = findLeaf(prev.layout, leafId ?? prev.focus) ?? leaves(prev.layout)[0];
      const at = after ? leaf.tabs.indexOf(after) + 1 : leaf.tabs.length;
      return {
        projects: [...prev.projects, { id: pid, name }],
        layout: insertTab(prev.layout, leaf.id, pid, at),
        focus: leaf.id,
      };
    });
  };

  const newProject = () => addProject(newId('p'), '');

  const moveTab = (pid: string, leafId: string, index: number) => {
    setWb(prev => {
      const src = leafOfTab(prev.layout, pid);
      if (!src) return prev;
      if (src.id === leafId) {
        const from = src.tabs.indexOf(pid);
        return { ...prev, layout: insertTab(prev.layout, leafId, pid, from < index ? index - 1 : index), focus: leafId };
      }
      const without = removeTab(prev.layout, pid);
      if (!findLeaf(without, leafId)) return prev;
      return { ...prev, layout: insertTab(without, leafId, pid, index), focus: leafId };
    });
  };

  const splitTab = (pid: string, leafId: string, side: Exclude<Side, 'center'>) => {
    setWb(prev => {
      const src = leafOfTab(prev.layout, pid);
      if (src && src.id === leafId && src.tabs.length === 1) return prev;
      const { layout, leafId: fresh } = splitWithTab(prev.layout, leafId, pid, side);
      return { ...prev, layout, focus: findLeaf(layout, fresh) ? fresh : prev.focus };
    });
  };

  const closeProject = (pid: string) => {
    const running = reports[pid]?.status === 'running';
    modal.confirm({
      title: t('project.close_title', { name: labelOf(pid) }),
      content: running ? `${t('project.close_running')} ${t('project.close_body')}` : t('project.close_body'),
      okText: t('project.close'),
      okButtonProps: { danger: true },
      cancelText: t('sim.control.cancel'),
      onOk: () => {
        dropProjectStorage(pid);
        setReports(prev => { const next = { ...prev }; delete next[pid]; return next; });
        setWb(prev => {
          let projects = prev.projects.filter(p => p.id !== pid);
          let layout = removeTab(prev.layout, pid);
          // the workbench always has a project to work in
          if (!projects.length) {
            const fresh = newId('p');
            projects = [{ id: fresh, name: '' }];
            const root = leaves(layout)[0];
            layout = insertTab(layout, root.id, fresh, 0);
          }
          const focus = findLeaf(layout, prev.focus) ? prev.focus : leaves(layout)[0].id;
          return { projects, layout, focus };
        });
      },
    });
  };

  const duplicateProject = (pid: string) => {
    const fresh = newId('p');
    copyProjectStorage(pid, fresh);
    const leaf = leafOfTab(wb.layout, pid);
    addProject(fresh, `${labelOf(pid)} ${t('project.copy_suffix')}`, leaf?.id, pid);
  };

  const renameProject = (pid: string, name: string) => {
    setWb(prev => ({ ...prev, projects: prev.projects.map(p => p.id === pid ? { ...p, name: name.trim() } : p) }));
  };

  const saveProject = (pid: string) => {
    const name = labelOf(pid);
    const file = exportProject(pid, name, engineVersion);
    const blob = new Blob([JSON.stringify(file, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${name.replace(/[\\/:*?"<>|]+/g, '_') || 'project'}.lmproject.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };

  const openRef = useRef<HTMLInputElement>(null);
  const openProjectFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    const pid = newId('p');
    try {
      const name = importProject(await file.text(), pid);
      addProject(pid, name || file.name.replace(/\.lmproject\.json$|\.json$/i, ''));
    } catch (err: any) {
      dropProjectStorage(pid);
      message.error(`${t('project.open_failed')}: ${err?.message ?? err}`);
    }
  };

  // ── where each pane's projects are drawn ────────────────────────────────────
  const containerRef = useRef<HTMLDivElement>(null);
  const slots = useRef(new Map<string, HTMLDivElement>());
  const [rects, setRects] = useState<Record<string, Rect>>({});
  const measure = useCallback(() => {
    const box = containerRef.current?.getBoundingClientRect();
    if (!box) return;
    const next: Record<string, Rect> = {};
    slots.current.forEach((el, id) => {
      const r = el.getBoundingClientRect();
      next[id] = { left: r.left - box.left, top: r.top - box.top, width: r.width, height: r.height };
    });
    setRects(prev => JSON.stringify(prev) === JSON.stringify(next) ? prev : next);
  }, []);
  useLayoutEffect(measure, [wb.layout, measure]);
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => measure());
    ro.observe(el);
    return () => ro.disconnect();
  }, [measure]);

  // ── dragging a tab ──────────────────────────────────────────────────────────
  const [dragTab, setDragTab] = useState<string | null>(null);
  const [dropMark, setDropMark] = useState<{ leafId: string; side?: Side; index?: number } | null>(null);
  const endDrag = () => { setDragTab(null); setDropMark(null); };

  const sideAt = (e: React.DragEvent, r: DOMRect): Side => {
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    const d = { left: x, right: 1 - x, top: y, bottom: 1 - y };
    const [side, dist] = (Object.entries(d) as [Side, number][]).sort((a, b) => a[1] - b[1])[0];
    return dist < EDGE ? side : 'center';
  };

  // ── resizing panes ──────────────────────────────────────────────────────────
  const [resizing, setResizing] = useState<'row' | 'column' | null>(null);
  const startResize = (e: React.MouseEvent, split: Extract<Pane, { kind: 'split' }>, i: number) => {
    e.preventDefault();
    const box = (e.currentTarget.parentElement as HTMLElement).getBoundingClientRect();
    const total = split.dir === 'row' ? box.width : box.height;
    const start = split.dir === 'row' ? e.clientX : e.clientY;
    const base = [...split.sizes];
    setResizing(split.dir);
    const move = (ev: MouseEvent) => {
      const delta = ((split.dir === 'row' ? ev.clientX : ev.clientY) - start) / Math.max(total, 1);
      const pair = base[i] + base[i + 1];
      const a = Math.min(pair - MIN_SHARE, Math.max(MIN_SHARE, base[i] + delta));
      const sizes = [...base];
      sizes[i] = a;
      sizes[i + 1] = pair - a;
      setWb(prev => ({ ...prev, layout: setSizes(prev.layout, split.id, sizes) }));
    };
    const up = () => {
      setResizing(null);
      window.removeEventListener('mousemove', move);
      window.removeEventListener('mouseup', up);
    };
    window.addEventListener('mousemove', move);
    window.addEventListener('mouseup', up);
  };

  // ── a tab and its menu ──────────────────────────────────────────────────────
  const [renaming, setRenaming] = useState<string | null>(null);

  const menuOf = (pid: string, leaf: LeafPane): MenuProps['items'] => [
    { key: 'rename', label: t('project.rename'), onClick: () => setRenaming(pid) },
    { key: 'duplicate', label: t('project.duplicate'), onClick: () => duplicateProject(pid) },
    { key: 'save', label: t('project.save'), onClick: () => saveProject(pid) },
    { type: 'divider' },
    { key: 'split_right', label: t('project.split_right'), disabled: leaf.tabs.length < 2, onClick: () => splitTab(pid, leaf.id, 'right') },
    { key: 'split_down', label: t('project.split_down'), disabled: leaf.tabs.length < 2, onClick: () => splitTab(pid, leaf.id, 'bottom') },
    { type: 'divider' },
    { key: 'close', label: t('project.close'), danger: true, onClick: () => closeProject(pid) },
  ];

  const renderTab = (pid: string, index: number, leaf: LeafPane, paneFocused: boolean) => {
    const active = leaf.active === pid;
    const running = reports[pid]?.status === 'running';
    const mark = dropMark && dropMark.leafId === leaf.id && dropMark.index !== undefined
      ? (dropMark.index === index ? 'before' : dropMark.index === index + 1 && index === leaf.tabs.length - 1 ? 'after' : null)
      : null;
    return (
      <Dropdown key={pid} trigger={['contextMenu']} menu={{ items: menuOf(pid, leaf) }}>
        <div
          data-testid={`project-tab-${pid}`}
          draggable={renaming !== pid}
          onDragStart={e => { e.dataTransfer.setData(TAB_MIME, pid); e.dataTransfer.effectAllowed = 'move'; setDragTab(pid); }}
          onDragEnd={endDrag}
          onDragOver={e => {
            if (!dragTab) return;
            e.preventDefault(); e.stopPropagation();
            const r = e.currentTarget.getBoundingClientRect();
            const at = e.clientX < r.left + r.width / 2 ? index : index + 1;
            setDropMark({ leafId: leaf.id, index: at });
          }}
          onDrop={e => {
            e.preventDefault(); e.stopPropagation();
            const id = e.dataTransfer.getData(TAB_MIME) || dragTab;
            const r = e.currentTarget.getBoundingClientRect();
            if (id) moveTab(id, leaf.id, e.clientX < r.left + r.width / 2 ? index : index + 1);
            endDrag();
          }}
          onClick={() => showTab(leaf.id, pid)}
          onDoubleClick={() => setRenaming(pid)}
          onMouseDown={e => { if (e.button === 1) { e.preventDefault(); closeProject(pid); } }}
          title={labelOf(pid)}
          style={{
            position: 'relative', display: 'flex', alignItems: 'center', gap: 6, height: TAB_BAR_H,
            padding: '0 6px 0 12px', maxWidth: 220, flexShrink: 0, cursor: 'pointer', userSelect: 'none',
            borderRight: `1px solid ${c.border}`,
            background: active ? c.bg : 'transparent',
            color: active ? c.text : c.textSec,
            boxShadow: active ? `inset 0 2px 0 ${paneFocused ? c.primary : c.textMute}` : 'none',
            opacity: dragTab === pid ? 0.5 : 1,
          }}
        >
          {mark && <span style={{ position: 'absolute', top: 4, bottom: 4, [mark === 'before' ? 'left' : 'right']: -1, width: 2, background: c.primary }} />}
          {running && <span title={t('project.running')} style={{ width: 6, height: 6, borderRadius: '50%', background: '#faad14', flexShrink: 0 }} />}
          {renaming === pid ? (
            <Input
              size="small" autoFocus defaultValue={wb.projects.find(p => p.id === pid)?.name || labelOf(pid)}
              onClick={e => e.stopPropagation()}
              onPressEnter={e => { renameProject(pid, (e.target as HTMLInputElement).value); setRenaming(null); }}
              onBlur={e => { renameProject(pid, e.target.value); setRenaming(null); }}
              onKeyDown={e => { if (e.key === 'Escape') setRenaming(null); }}
              style={{ width: 150, height: 22 }}
            />
          ) : (
            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontSize: 'calc(var(--lm-font-size, 14px) * 0.9)', fontWeight: active ? 600 : 400 }}>
              {labelOf(pid)}
            </span>
          )}
          <span
            role="button" aria-label={t('project.close')}
            onClick={e => { e.stopPropagation(); closeProject(pid); }}
            style={{ display: 'flex', padding: 3, borderRadius: 3, color: c.textMute, fontSize: 10 }}
          ><CloseOutlined /></span>
        </div>
      </Dropdown>
    );
  };

  const renderLeaf = (leaf: LeafPane) => {
    const paneFocused = leaf.id === focusLeaf?.id;
    return (
      <div key={leaf.id} style={{ flex: 1, minWidth: 0, minHeight: 0, display: 'flex', flexDirection: 'column' }}
        onMouseDownCapture={() => setFocus(leaf.id)}>
        <div
          data-testid={`pane-tabs-${leaf.id}`}
          onDragOver={e => { if (dragTab) { e.preventDefault(); setDropMark({ leafId: leaf.id, index: leaf.tabs.length }); } }}
          onDrop={e => { e.preventDefault(); const id = e.dataTransfer.getData(TAB_MIME) || dragTab; if (id) moveTab(id, leaf.id, leaf.tabs.length); endDrag(); }}
          style={{
            height: TAB_BAR_H, flexShrink: 0, display: 'flex', alignItems: 'stretch',
            background: c.panel, borderBottom: `1px solid ${c.border}`, overflowX: 'auto', overflowY: 'hidden',
          }}
        >
          {leaf.tabs.map((pid, i) => renderTab(pid, i, leaf, paneFocused))}
          <Tooltip title={t('project.new')} placement="bottom">
            <button data-testid="project-new" aria-label={t('project.new')} onClick={() => { setFocus(leaf.id); newProject(); }}
              style={{ border: 'none', background: 'none', color: c.textSec, cursor: 'pointer', padding: '0 10px', flexShrink: 0 }}>
              <PlusOutlined />
            </button>
          </Tooltip>
          <Tooltip title={t('project.open')} placement="bottom">
            <button data-testid="project-open" aria-label={t('project.open')} onClick={() => { setFocus(leaf.id); openRef.current?.click(); }}
              style={{ border: 'none', background: 'none', color: c.textSec, cursor: 'pointer', padding: '0 8px', flexShrink: 0 }}>
              <FolderOpenOutlined />
            </button>
          </Tooltip>
          <div style={{ flex: 1 }} />
        </div>
        <div
          ref={el => { if (el) slots.current.set(leaf.id, el); else slots.current.delete(leaf.id); }}
          style={{ flex: 1, minWidth: 0, minHeight: 0 }}
        />
      </div>
    );
  };

  const renderPane = (p: Pane): React.ReactNode => {
    if (p.kind === 'leaf') return renderLeaf(p);
    const items: React.ReactNode[] = [];
    p.children.forEach((child, i) => {
      if (i > 0) {
        items.push(
          <div
            key={`g-${child.id}`}
            data-testid={`pane-gutter-${p.id}-${i - 1}`}
            onMouseDown={e => startResize(e, p, i - 1)}
            style={{
              flex: '0 0 4px', background: c.border,
              cursor: p.dir === 'row' ? 'col-resize' : 'row-resize',
            }}
          />,
        );
      }
      items.push(
        <div key={child.id} style={{ flex: `${p.sizes[i]} 1 0`, minWidth: 0, minHeight: 0, display: 'flex' }}>
          {renderPane(child)}
        </div>,
      );
    });
    return <div style={{ flex: 1, minWidth: 0, minHeight: 0, display: 'flex', flexDirection: p.dir }}>{items}</div>;
  };

  // which pane shows which project, and whether it is in front there
  const placement = useMemo(() => {
    const m = new Map<string, { leafId: string; shown: boolean }>();
    leaves(wb.layout).forEach(l => l.tabs.forEach(pid => m.set(pid, { leafId: l.id, shown: l.active === pid })));
    return m;
  }, [wb.layout]);

  // the number of top folders of the model library, 0 until it has loaded; tests wait on it
  return (
    <div ref={containerRef} data-testid="workbench" data-library={storyTree.length} style={{ flex: 1, minWidth: 0, minHeight: 0, display: 'flex', position: 'relative', overflow: 'hidden' }}>
      <input ref={openRef} type="file" accept=".json" style={{ display: 'none' }} onChange={openProjectFile} />
      {renderPane(wb.layout)}

      {/* every project, placed on the pane that shows it */}
      {wb.projects.map(p => {
        const at = placement.get(p.id);
        const r = at ? rects[at.leafId] : undefined;
        const shown = !!(at?.shown && r);
        return (
          <div
            key={p.id}
            data-testid={`project-${p.id}`}
            onMouseDownCapture={() => { if (at) setFocus(at.leafId); }}
            style={{
              position: 'absolute', display: shown ? 'flex' : 'none', overflow: 'hidden',
              left: r?.left ?? 0, top: r?.top ?? 0, width: r?.width ?? 0, height: r?.height ?? 0,
            }}
          >
            <ProjectView
              projectId={p.id} focused={p.id === focusedPid}
              isDarkMode={isDarkMode} fontSize={fontSize}
              storyTree={storyTree} setStoryTree={setStoryTree}
              onReport={onReport}
            />
          </div>
        );
      })}

      {/* while a tab is dragged, each pane shows where a drop would put it */}
      {dragTab && leaves(wb.layout).map(l => {
        const r = rects[l.id];
        if (!r) return null;
        const side = dropMark?.leafId === l.id ? dropMark.side : undefined;
        const zone: React.CSSProperties | null = !side ? null
          : side === 'center' ? { inset: 0 }
          : side === 'left' ? { left: 0, top: 0, bottom: 0, width: '50%' }
          : side === 'right' ? { right: 0, top: 0, bottom: 0, width: '50%' }
          : side === 'top' ? { left: 0, right: 0, top: 0, height: '50%' }
          : { left: 0, right: 0, bottom: 0, height: '50%' };
        return (
          <div
            key={`drop-${l.id}`}
            data-testid={`pane-drop-${l.id}`}
            onDragOver={e => { e.preventDefault(); setDropMark({ leafId: l.id, side: sideAt(e, e.currentTarget.getBoundingClientRect()) }); }}
            onDragLeave={() => setDropMark(m => (m?.leafId === l.id && m.side ? null : m))}
            onDrop={e => {
              e.preventDefault();
              const id = e.dataTransfer.getData(TAB_MIME) || dragTab;
              const s = sideAt(e, e.currentTarget.getBoundingClientRect());
              if (id) { if (s === 'center') moveTab(id, l.id, l.tabs.length); else splitTab(id, l.id, s); }
              endDrag();
            }}
            style={{ position: 'absolute', left: r.left, top: r.top, width: r.width, height: r.height, zIndex: 20 }}
          >
            {zone && <div style={{ position: 'absolute', ...zone, background: `${c.primary}33`, border: `2px solid ${c.primary}`, pointerEvents: 'none' }} />}
          </div>
        );
      })}

      {/* while panes are resized, nothing below takes the pointer, an embedded page included */}
      {resizing && <div style={{ position: 'fixed', inset: 0, zIndex: 30, cursor: resizing === 'row' ? 'col-resize' : 'row-resize' }} />}
    </div>
  );
};

export default Workbench;
