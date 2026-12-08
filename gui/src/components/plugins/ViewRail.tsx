// gui/src/components/plugins/ViewRail.tsx
// A vertical strip between the model tree and the main area. Every page a project shows is a button on it: the views
// that ship with the engine (Overview, Simulation, Optimization, the model editor) and the bundle plugins. Each project
// chooses its own pages: the buttons can be dragged into any order, and the pages button at the foot of the strip, or
// a right-click on the strip, lists every page by group with a tick to show or hide it. A right-click on a button
// opens that page beside the main one, closes the page beside, or hides the button. The order, the hidden buttons and
// the page beside belong to the project and are kept with it (useCore). While the model library is being edited the
// other pages are locked and the editor's button has a cross that closes it. In the compact display style the buttons
// are icons only, with the label in the tip.

import React, { useMemo, useState } from 'react';
import { Checkbox, Dropdown, Tooltip } from 'antd';
import type { MenuProps } from 'antd';
import {
  AppstoreAddOutlined, AppstoreOutlined, ApartmentOutlined, BarChartOutlined, BoxPlotOutlined, CloseOutlined, ClusterOutlined,
  DotChartOutlined, FileTextOutlined, LeftOutlined, PictureOutlined, RightOutlined, TableOutlined, UserOutlined,
} from '@ant-design/icons';
import type { getC } from '../../core/theme';
import type { BundlePlugin } from './usePlugins';
import { useDensity } from '../../core/density';

export type BuiltinView = string;

// The tips open to the right, over the toolbar of the main area. If the pointer could enter a tip it would stay open
// and take the click meant for the button below it, so the tips let the pointer through.
const NO_POINTER = { root: { pointerEvents: 'none' as const } };

// Groups of pages in the pages menu, in this order. A plugin names its group in ui.group; a group this list does not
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
  // the views that ship with the engine, in default order: Overview, Simulation, Optimization, the model editor
  builtins: { key: BuiltinView; label: string; icon: React.ReactNode }[];
  plugins: BundlePlugin[];
  // the order the buttons were dragged into and the buttons hidden, both chosen by the project
  order: string[];
  hidden: string[];
  onOrderChange: (ids: string[]) => void;
  onHiddenChange: (ids: string[]) => void;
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
  // the model tree's collapse toggle
  treeCollapsed: boolean;
  onToggleTree: () => void;
  treeToggleLabel: string;
  // the menus
  labels: { pages: string; reset: string; openBeside: string; closeBeside: string; hide: string };
  groupLabel: (group: string) => string;
  c: ReturnType<typeof getC>;
}

interface Item { id: string; label: string; icon: React.ReactNode; builtin: boolean; group: string }

const ViewRail: React.FC<Props> = ({
  builtins, plugins, order, hidden, onOrderChange, onHiddenChange, activeId, sideId,
  onSelectBuiltin, onSelectPlugin, onOpenBeside, onCloseBeside,
  builderOpen, builderCloseLabel, builderLockedTip, onCloseBuilder,
  treeCollapsed, onToggleTree, treeToggleLabel, labels, groupLabel, c,
}) => {
  const [dragId, setDragId] = useState<string | null>(null);
  const [dropBefore, setDropBefore] = useState<string | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [pagesOpen, setPagesOpen] = useState(false);
  const compact = useDensity() === 'compact';

  // every button there could be, in the order the project chose
  const all = useMemo<Item[]>(() => {
    const defaults: Item[] = [
      ...builtins.map(b => ({ id: b.key, label: b.label, icon: b.icon, builtin: true, group: 'basic' })),
      ...plugins.map(p => ({
        id: p.id, label: p.title, icon: (p.icon && PLUGIN_ICONS[p.icon]) || <AppstoreOutlined />, builtin: false, group: p.group,
      })),
    ];
    const byId = new Map(defaults.map(i => [i.id, i]));
    const first = order.filter(id => byId.has(id)).map(id => byId.get(id)!);
    const rest = defaults.filter(i => !order.includes(i.id));
    return [...first, ...rest];
  }, [builtins, plugins, order]);

  // the editor stays on the rail while it is open, so it can always be closed
  const shown = all.filter(i => !hidden.includes(i.id) || (i.id === 'builder' && builderOpen));

  const moveBefore = (id: string, beforeId: string) => {
    if (id === beforeId) return;
    const ids = all.map(i => i.id).filter(x => x !== id);
    const at = ids.indexOf(beforeId);
    ids.splice(at < 0 ? ids.length : at, 0, id);
    onOrderChange(ids);
  };

  const toggleHidden = (id: string) => {
    onHiddenChange(hidden.includes(id) ? hidden.filter(x => x !== id) : [...hidden, id]);
  };

  const resetLayout = () => { onOrderChange([]); onHiddenChange([]); };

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

  // every page, by group, with a tick to show or hide it
  const groups = [...new Set(all.map(i => i.group))].sort((a, b) => groupRank(a) - groupRank(b) || a.localeCompare(b));
  const menuItems: MenuProps['items'] = [
    ...groups.map(g => ({
      key: `__group_${g}`, label: groupLabel(g), type: 'group' as const,
      children: all.filter(i => i.group === g).map(i => ({
        key: i.id,
        label: (
          <span data-testid={`rail-menu-${i.id}`} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Checkbox checked={!hidden.includes(i.id)} />
            <span style={{ display: 'flex', fontSize: 14 }}>{i.icon}</span>
            <span>{i.label}</span>
          </span>
        ),
      })),
    })),
    { type: 'divider' as const },
    { key: '__reset', label: <span data-testid="rail-menu-reset">{labels.reset}</span> },
  ];
  const onMenuClick = ({ key }: { key: string }) => {
    if (key === '__reset') resetLayout();
    else if (!key.startsWith('__')) toggleHidden(key);
  };
  // the menus stay open while ticks are clicked, and close on a click elsewhere
  const keepOpen = (set: (v: boolean) => void) => (open: boolean, info?: { source: 'trigger' | 'menu' }) => {
    if (!open && info?.source === 'menu') return;
    set(open);
  };

  // the right-click menu of one button
  const itemMenu = (i: Item): MenuProps['items'] => [
    {
      key: 'beside',
      label: <span data-testid={`rail-beside-${i.id}`}>{labels.openBeside}</span>,
      disabled: builderOpen || i.id === 'builder' || i.id === activeId || i.id === sideId,
    },
    ...(i.id === sideId ? [{ key: 'close', label: <span data-testid={`rail-close-beside-${i.id}`}>{labels.closeBeside}</span> }] : []),
    { key: 'hide', label: <span data-testid={`rail-hide-${i.id}`}>{labels.hide}</span>, disabled: i.id === 'builder' && builderOpen },
  ];
  const onItemMenu = (i: Item) => ({ key }: { key: string }) => {
    if (key === 'beside') onOpenBeside(i.id);
    if (key === 'close') onCloseBeside();
    if (key === 'hide') { if (i.id === sideId) onCloseBeside(); toggleHidden(i.id); }
  };

  return (
    <Dropdown
      trigger={['contextMenu']}
      open={menuOpen}
      onOpenChange={keepOpen(setMenuOpen)}
      menu={{ items: menuItems, selectable: false, onClick: onMenuClick }}
    >
      <div
        data-testid="view-rail"
        style={{
          width: compact ? 36 : 84, flexShrink: 0, display: 'flex', flexDirection: 'column', overflowY: 'auto',
          background: c.panel, borderLeft: `1px solid ${c.border}`, borderRight: `1px solid ${c.border}`,
        }}
      >
        <Tooltip title={treeToggleLabel} placement="right" styles={NO_POINTER}>
          <button
            onClick={onToggleTree}
            aria-label={treeToggleLabel}
            data-testid="view-rail-tree-toggle"
            style={{ width: '100%', height: 24, padding: 0, border: 'none', outline: 'none', cursor: 'pointer', background: 'transparent', color: c.textMute, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
          >
            {treeCollapsed ? <RightOutlined style={{ fontSize: 11 }} /> : <LeftOutlined style={{ fontSize: 11 }} />}
          </button>
        </Tooltip>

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
          <Dropdown
            trigger={['click']}
            placement="topLeft"
            open={pagesOpen}
            onOpenChange={keepOpen(setPagesOpen)}
            menu={{ items: menuItems, selectable: false, onClick: onMenuClick }}
          >
            <span>
              <Tooltip title={labels.pages} placement="right" styles={NO_POINTER}>
                <button
                  aria-label={labels.pages}
                  data-testid="view-rail-pages"
                  style={{ width: '100%', height: 30, padding: 0, border: 'none', borderTop: `1px solid ${c.border}`, outline: 'none', cursor: 'pointer', background: 'transparent', color: c.textMute, display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                >
                  <AppstoreAddOutlined style={{ fontSize: 15 }} />
                </button>
              </Tooltip>
            </span>
          </Dropdown>
        </div>
      </div>
    </Dropdown>
  );
};

export default ViewRail;
