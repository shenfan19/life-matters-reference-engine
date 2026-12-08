// gui/src/components/plugins/ViewRail.tsx
// A vertical strip at the left of a project. Every page on it is a button: the views that ship with the engine
// (Models, Overview, Simulation, Optimization, the model editor) and the bundle plugins, all called plugins in the
// interface. A project lists its own pages, in the order the buttons are dragged into, and starts with the default ones
// (registry.ts). The plus at the foot of the strip opens the plugin library, which lists every page by group with what
// it does and adds it to the strip; a right-click on the empty strip opens the library or restores the default pages.
// A right-click on a button opens that page beside the main one, closes the page beside, or removes the button. The
// pages, the page beside and its side belong to the project and are kept with it (useCore, ADR 0173). While the model
// library is being edited the other pages are locked and the editor's button has a cross that closes it. In the compact
// display style the buttons are icons only, with the label in the tip.

import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Button, Dropdown, Modal, Tooltip } from 'antd';
import type { MenuProps } from 'antd';
import {
  AppstoreOutlined, PlusOutlined, ApartmentOutlined, BarChartOutlined, BoxPlotOutlined, CloseOutlined, ClusterOutlined,
  DotChartOutlined, FileTextOutlined, PictureOutlined, TableOutlined, UserOutlined,
} from '@ant-design/icons';
import type { getC } from '../../core/theme';
import type { BundlePlugin } from './usePlugins';
import { useDensity } from '../../core/density';

export type BuiltinView = string;

// The tips open to the right, over the toolbar of the main area. If the pointer could enter a tip it would stay open
// and take the click meant for the button below it, so the tips let the pointer through.
const NO_POINTER = { root: { pointerEvents: 'none' as const } };

// Groups of pages in the plugin library, in this order. A plugin names its group in ui.group; a group this list does not
// know comes after these, by name, and 'other' comes last.
const GROUP_ORDER = ['basic', 'model', 'analysis', 'export'];
const groupRank = (g: string) => {
  const i = GROUP_ORDER.indexOf(g);
  return i >= 0 ? i : g === 'other' ? GROUP_ORDER.length + 1 : GROUP_ORDER.length;
};

// Icons a plugin manifest may name in ui.icon. An unknown name falls back to AppstoreOutlined.
const PLUGIN_ICONS: Record<string, React.ReactNode> = {
  ApartmentOutlined: <ApartmentOutlined />,
  AppstoreOutlined: <AppstoreOutlined />,
  BarChartOutlined: <BarChartOutlined />,
  BoxPlotOutlined: <BoxPlotOutlined />,
  ClusterOutlined: <ClusterOutlined />,
  DotChartOutlined: <DotChartOutlined />,
  FileTextOutlined: <FileTextOutlined />,
  PictureOutlined: <PictureOutlined />,
  TableOutlined: <TableOutlined />,
  UserOutlined: <UserOutlined />,
};

interface Props {
  // the views that ship with the engine, in default order, with the line that describes each in the library
  builtins: { key: BuiltinView; label: string; icon: React.ReactNode; desc: string }[];
  plugins: BundlePlugin[];
  // the pages on the rail, in order, chosen by the project
  pages: string[];
  onPagesChange: (ids: string[]) => void;
  // the pages a project starts with, restored from the menu of the strip
  defaultPages: string[];
  // removing a page is the shell's: it may be the main page or the page beside
  onRemove: (id: string) => void;
  // the highlighted button: a view id or a plugin id
  activeId: string;
  // the page shown beside the main one, marked on its button
  sideId: string | null;
  onSelectBuiltin: (key: BuiltinView) => void;
  onSelectPlugin: (id: string) => void;
  onOpenBeside: (id: string) => void;
  onCloseBeside: () => void;
  // model library editing: while it is open the other views are locked and its button has a close cross
  builderOpen: boolean;
  builderCloseLabel: string;
  builderLockedTip: string;
  onCloseBuilder: () => void;
  // the menus and the plugin library
  labels: {
    library: string; add: string; added: string; reset: string;
    openBeside: string; closeBeside: string; remove: string;
  };
  groupLabel: (group: string) => string;
  c: ReturnType<typeof getC>;
}

interface Item { id: string; label: string; icon: React.ReactNode; builtin: boolean; group: string; desc: string }

const ViewRail: React.FC<Props> = ({
  builtins, plugins, pages, onPagesChange, defaultPages, onRemove, activeId, sideId,
  onSelectBuiltin, onSelectPlugin, onOpenBeside, onCloseBeside,
  builderOpen, builderCloseLabel, builderLockedTip, onCloseBuilder,
  labels, groupLabel, c,
}) => {
  const [dragId, setDragId] = useState<string | null>(null);
  const [dropBefore, setDropBefore] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [libraryOpen, setLibraryOpen] = useState(false);
  // The list of the plugin library holds the focus: when the library opens, so that Escape closes it at once rather
  // than after the dialog has finished appearing, and after a page is added, because the button that added it is
  // disabled then and would leave the focus outside the dialog, where Escape no longer closes it.
  const libraryRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!libraryOpen) return;
    const id = requestAnimationFrame(() => libraryRef.current?.focus());
    return () => cancelAnimationFrame(id);
  }, [libraryOpen]);
  const compact = useDensity() === 'compact';

  // every page there is, built-in views first
  const all = useMemo<Item[]>(() => [
    ...builtins.map(b => ({ id: b.key, label: b.label, icon: b.icon, builtin: true, group: 'basic', desc: b.desc })),
    ...plugins.map(p => ({
      id: p.id, label: p.title, icon: (p.icon && PLUGIN_ICONS[p.icon]) || <AppstoreOutlined />, builtin: false, group: p.group,
      desc: p.description,
    })),
  ], [builtins, plugins]);
  const byId = useMemo(() => new Map(all.map(i => [i.id, i])), [all]);

  // the pages on the rail, in the project's order; a plugin the backend no longer lists is skipped
  const shown = pages.map(id => byId.get(id)).filter((i): i is Item => !!i);

  const moveBefore = (id: string, beforeId: string) => {
    if (id === beforeId) return;
    const ids = pages.filter(x => x !== id);
    const at = ids.indexOf(beforeId);
    ids.splice(at < 0 ? ids.length : at, 0, id);
    onPagesChange(ids);
  };

  const button = (opts: {
    key: string; label: string; icon: React.ReactNode; active: boolean; beside?: boolean;
    onClick?: () => void; locked?: boolean; tip?: string; testId?: string;
  }) => {
    const { key, label, icon, active, beside, onClick, locked, tip, testId } = opts;
    const color = locked ? c.textMute : (active || beside ? c.primary : c.textSec);
    return (
      <Tooltip key={key} title={tip ?? label} placement="right" styles={NO_POINTER}>
        <button
          onClick={() => { if (!locked && onClick) onClick(); }}
          aria-label={label}
          aria-pressed={active}
          data-beside={beside || undefined}
          aria-disabled={locked || undefined}
          data-testid={testId ?? `view-rail-${key}`}
          style={{
            width: '100%', padding: compact ? '6px 0' : '7px 2px 6px', border: 'none', outline: 'none',
            cursor: locked ? 'not-allowed' : (onClick ? 'pointer' : 'default'),
            display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3,
            color, opacity: locked ? 0.6 : 1,
            background: active ? c.activeBg : 'transparent',
            borderLeft: `2px ${beside ? 'dashed' : 'solid'} ${active || beside ? c.primary : 'transparent'}`,
          }}
        >
          <span style={{ fontSize: compact ? 16 : 18, lineHeight: 0, display: 'flex' }}>{icon}</span>
          {!compact && <span style={{
            fontSize: 11, lineHeight: 1.15, maxWidth: '100%', padding: '0 2px', boxSizing: 'border-box',
            overflow: 'hidden', textAlign: 'center', overflowWrap: 'anywhere',
            display: '-webkit-box', WebkitBoxOrient: 'vertical', WebkitLineClamp: 2,
            fontWeight: active ? 600 : 400,
          }}>{label}</span>}
        </button>
      </Tooltip>
    );
  };

  // the menu of the empty strip
  const stripMenu: MenuProps['items'] = [
    { key: 'library', label: <span data-testid="rail-menu-library">{labels.library}</span> },
    { key: 'reset', label: <span data-testid="rail-menu-reset">{labels.reset}</span> },
  ];
  const onStripMenu = ({ key }: { key: string }) => {
    setMenuOpen(false);
    if (key === 'library') setLibraryOpen(true);
    if (key === 'reset') onPagesChange(defaultPages);
  };

  // the plugin library: every page by group
  const groups = [...new Set(all.map(i => i.group))].sort((a, b) => groupRank(a) - groupRank(b) || a.localeCompare(b));
  const library = (
    <Modal open={libraryOpen} onCancel={() => setLibraryOpen(false)} footer={null} title={labels.library} width={560}
      styles={{ body: { maxHeight: '65vh', overflowY: 'auto' } }}>
      <div data-testid="plugin-library" ref={libraryRef} tabIndex={-1} style={{ outline: 'none' }}>
        {groups.map(g => (
          <div key={g} style={{ marginBottom: 12 }}>
            <div style={{ fontSize: '0.8em', color: c.textMute, textTransform: 'uppercase', letterSpacing: '0.06em', margin: '4px 0' }}>{groupLabel(g)}</div>
            {all.filter(i => i.group === g).map(i => {
              const on = pages.includes(i.id);
              return (
                <div key={i.id} data-testid={`plugin-library-${i.id}`}
                  style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '6px 4px', borderBottom: `1px solid ${c.border}` }}>
                  <span style={{ fontSize: 18, display: 'flex', color: c.textSec }}>{i.icon}</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ color: c.text, fontWeight: 600 }}>{i.label}</div>
                    {i.desc && <div title={i.desc} style={{ color: c.textMute, fontSize: '0.85em', lineHeight: 1.4, overflow: 'hidden', display: '-webkit-box', WebkitBoxOrient: 'vertical', WebkitLineClamp: 2 }}>{i.desc}</div>}
                  </div>
                  <Button size="small" type={on ? 'text' : 'primary'} disabled={on}
                    data-testid={`plugin-library-add-${i.id}`}
                    onClick={() => { onPagesChange([...pages, i.id]); libraryRef.current?.focus(); }}>
                    {on ? labels.added : labels.add}
                  </Button>
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </Modal>
  );

  // the right-click menu of one button
  const itemMenu = (i: Item): MenuProps['items'] => [
    {
      key: 'beside',
      label: <span data-testid={`rail-beside-${i.id}`}>{labels.openBeside}</span>,
      disabled: builderOpen || i.id === 'builder' || i.id === activeId || i.id === sideId,
    },
    ...(i.id === sideId ? [{ key: 'close', label: <span data-testid={`rail-close-beside-${i.id}`}>{labels.closeBeside}</span> }] : []),
    {
      key: 'remove', label: <span data-testid={`rail-remove-${i.id}`}>{labels.remove}</span>,
      disabled: (builderOpen && (i.id === 'builder' || i.id === 'library')) || shown.length <= 1,
    },
  ];
  const onItemMenu = (i: Item) => ({ key }: { key: string }) => {
    if (key === 'beside') onOpenBeside(i.id);
    if (key === 'close') onCloseBeside();
    if (key === 'remove') onRemove(i.id);
  };

  return (
    <Dropdown
      trigger={['contextMenu']}
      open={menuOpen}
      onOpenChange={setMenuOpen}
      menu={{ items: stripMenu, selectable: false, onClick: onStripMenu }}
    >
      <div
        data-testid="view-rail"
        style={{
          width: compact ? 36 : 84, flexShrink: 0, display: 'flex', flexDirection: 'column', overflowY: 'auto',
          background: c.panel, borderLeft: `1px solid ${c.border}`, borderRight: `1px solid ${c.border}`,
        }}
      >
        {shown.map(i => {
          const isBuilder = i.id === 'builder';
          const locked = builderOpen && !isBuilder;
          return (
            // a right-click on a button opens its own menu, not the strip's
            <div key={i.id} onContextMenu={e => e.stopPropagation()}>
              <Dropdown trigger={['contextMenu']} menu={{ items: itemMenu(i), onClick: onItemMenu(i) }}>
                <div
                  draggable
                  data-testid={`rail-slot-${i.id}`}
                  onDragStart={e => { setDragId(i.id); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', i.id); }}
                  onDragOver={e => { if (dragId && dragId !== i.id) { e.preventDefault(); setDropBefore(i.id); } }}
                  onDrop={e => { e.preventDefault(); if (dragId) moveBefore(dragId, i.id); setDragId(null); setDropBefore(null); }}
                  onDragEnd={() => { setDragId(null); setDropBefore(null); }}
                  style={{
                    position: 'relative',
                    opacity: dragId === i.id ? 0.4 : 1,
                    borderTop: `2px solid ${dropBefore === i.id && dragId ? c.primary : 'transparent'}`,
                  }}
                >
                  {button({
                    key: i.id, label: i.label, icon: i.icon,
                    active: activeId === i.id, beside: sideId === i.id && !builderOpen,
                    onClick: () => (i.builtin ? onSelectBuiltin(i.id) : onSelectPlugin(i.id)),
                    locked, tip: locked ? builderLockedTip : i.label,
                    testId: i.builtin ? (isBuilder ? 'view-rail-builder' : `center-tab-${i.id}`) : `plugin-rail-${i.id}`,
                  })}
                  {isBuilder && builderOpen && (
                    <Tooltip title={builderCloseLabel} placement="right" styles={NO_POINTER}>
                      <button
                        onClick={onCloseBuilder}
                        aria-label={builderCloseLabel}
                        data-testid="view-rail-builder-close"
                        style={{ position: 'absolute', top: 2, right: 2, width: 18, height: 18, padding: 0, border: 'none', outline: 'none', cursor: 'pointer', borderRadius: 4, background: 'transparent', color: c.textMute, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                      >
                        <CloseOutlined style={{ fontSize: 10 }} />
                      </button>
                    </Tooltip>
                  )}
                </div>
              </Dropdown>
            </div>
          );
        })}
        {/* Dropping below the last button moves the dragged one to the end; the empty rest of the rail is also where a right-click lands. */}
        <div
          data-testid="plugin-rail-end"
          onDragOver={e => { if (dragId) { e.preventDefault(); setDropBefore('__end__'); } }}
          onDrop={e => { e.preventDefault(); if (dragId) moveBefore(dragId, '__end__'); setDragId(null); setDropBefore(null); }}
          style={{ flex: 1, minHeight: 24, borderTop: `2px solid ${dropBefore === '__end__' && dragId ? c.primary : 'transparent'}` }}
        />
        <div onContextMenu={e => e.stopPropagation()}>
          <Tooltip title={labels.library} placement="right" styles={NO_POINTER}>
            <button
              aria-label={labels.library}
              data-testid="view-rail-add"
              onClick={() => setLibraryOpen(true)}
              style={{ width: '100%', height: 30, padding: 0, border: 'none', borderTop: `1px solid ${c.border}`, outline: 'none', cursor: 'pointer', background: 'transparent', color: c.textMute, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
            >
              <PlusOutlined style={{ fontSize: 15 }} />
            </button>
          </Tooltip>
        </div>
        {library}
      </div>
    </Dropdown>
  );
};

export default ViewRail;
