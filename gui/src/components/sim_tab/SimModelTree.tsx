import React from 'react';
import { Button, Empty, Input, Spin, Tooltip, Tree } from 'antd';
import {
  CaretRightFilled, CloseCircleOutlined, ClusterOutlined, FilterOutlined,
  FolderOutlined, LoadingOutlined, ReloadOutlined,
  UnorderedListOutlined, EditOutlined, PlusOutlined, UploadOutlined,
  ScissorOutlined, StarFilled, StarOutlined, CheckSquareOutlined,
} from '@ant-design/icons';
import type { DataNode, ModelFile } from '../../types';
import { getC } from '../../core/theme';
import { useFavorites, toggleFavorite } from '../../core/favorites';

export interface SimModelTreeProps {
  // a number of pixels for a panel of fixed width; without it the tree fills the page it is on
  width?: number;
  SECTION_H: number;
  storyTree: DataNode[];
  storyFilter: string;
  setStoryFilter: (v: string) => void;
  storyViewMode: 'tree' | 'list';
  setStoryViewMode: (v: 'tree' | 'list') => void;
  expandedKeys: React.Key[];
  setExpandedKeys: React.Dispatch<React.SetStateAction<React.Key[]>>;
  selectedKey: string | null;
  treeLoading: boolean;
  total: number;
  isDarkMode: boolean;
  c: ReturnType<typeof getC>;
  t: (key: string, params?: Record<string, string | number>) => string;
  loadFileContent: (path: string, opts?: { preserveTab?: boolean }) => Promise<ModelFile | null>;
  handleSelect: (keys: React.Key[]) => void;
  handleTreeNodeClick: (e: React.MouseEvent, node: DataNode) => void;
  // Running state
  runningModelKey: string | null;
  runningModelTitle?: string | null;
  onNavigateToRunning?: () => void;
  // Builder mode
  builderMode?: boolean;
  builderCheckedFiles?: string[];
  onToggleBuilderFile?: (key: string) => void;
  onOpenBuilder?: () => void;
  onNewFile?: () => void;
  onSplitFile?: () => void;
  splitting?: boolean;
  onImportFile?: () => void;
  onBuilderUpload?: () => void;
  sessionModels?: ModelFile[];
  onSelectSessionModel?: (model: ModelFile) => void;
  onClearSessionModel?: (key: string) => void;
  scsMode?: boolean;
  sessionKeys?: Set<string>;
  onReloadModel?: () => void;
  // Multi-select mode, used while a plugin that asked for ui.model_selection: multi is open.
  // It shows the same checkboxes as the builder, with its own list of ticked keys.
  multiSelectMode?: boolean;
  multiCheckedKeys?: string[];
  onToggleMultiChecked?: (key: string) => void;
  onClearMultiChecked?: () => void;
  // A plugin may filter the tree to some models; the bar names the filter and clears it.
  filterLabel?: string | null;
  filterCount?: number;
  onClearFilter?: () => void;
  // A click on a model (ADR 0174): with Ctrl or Cmd it is added to the selection or taken out, with Shift the models
  // between the last one clicked and this one are added; `order` is the models as the library shows them.
  onPick?: (key: string, mods: { add: boolean; range: boolean }, order: string[]) => void;
  // the switch that shows a checkbox on every model
  pickMany?: boolean;
  onTogglePickMany?: () => void;
}

const modsOf = (e: React.MouseEvent | MouseEvent) => ({ add: e.ctrlKey || e.metaKey, range: e.shiftKey });

// A model matches the search text when the text is part of its title or of its path.
const matchesText = (n: any, text: string) =>
  !text || String(n.titleStr || n.title || '').toLowerCase().includes(text) || String(n.key).toLowerCase().includes(text);

// The folders above a model, for the second line of a list row.
const folderOf = (key: unknown) => String(key).split('/').slice(0, -1).join(' › ');

// The star of a model: filled for a favorite, shown on hover for the others.
const FavStar: React.FC<{ modelKey: string; on: boolean; c: ReturnType<typeof getC>; t: SimModelTreeProps['t'] }> = ({ modelKey, on, c, t }) => (
  <span
      title={on ? t('sim.tree.unfavorite') : t('sim.tree.favorite')}
      className={on ? 'lm-fav lm-fav-on' : 'lm-fav'}
      data-testid={`model-fav-${modelKey}`}
      role="button" aria-pressed={on}
      onClick={e => { e.stopPropagation(); toggleFavorite(modelKey); }}
      style={{ display: 'inline-flex', alignItems: 'center', padding: '0 4px', cursor: 'pointer', color: on ? '#d4a017' : c.textMute, flexShrink: 0 }}
    >
      {on ? <StarFilled /> : <StarOutlined />}
    </span>
);

const SimModelTree: React.FC<SimModelTreeProps> = ({
  width, SECTION_H, storyTree, storyFilter, setStoryFilter,
  storyViewMode, setStoryViewMode, expandedKeys, setExpandedKeys,
  selectedKey, treeLoading,
  total, isDarkMode, c, t,
  handleSelect,
  runningModelKey, onNavigateToRunning,
  builderMode = false,
  builderCheckedFiles = [],
  onToggleBuilderFile,
  onOpenBuilder,
  onNewFile,
  onSplitFile,
  splitting = false,
  onImportFile,
  onBuilderUpload,
  sessionModels = [],
  onSelectSessionModel,
  onClearSessionModel,
  scsMode = false,
  sessionKeys = new Set<string>(),
  onReloadModel,
  multiSelectMode = false,
  multiCheckedKeys = [],
  onToggleMultiChecked,
  onClearMultiChecked,
  filterLabel = null,
  filterCount = 0,
  onClearFilter,
  onPick,
  pickMany = false,
  onTogglePickMany,
}) => {
  const favorites = useFavorites();
  const favSet = React.useMemo(() => new Set(favorites), [favorites]);
  const checkboxMode = builderMode || multiSelectMode;
  const checkedList = builderMode ? builderCheckedFiles : multiCheckedKeys;
  const toggleChecked = builderMode ? onToggleBuilderFile : onToggleMultiChecked;
  const flattenTree = (nodes: DataNode[]): any[] => {
    let flat: any[] = [];
    nodes.forEach(n => {
      if (n.isLeaf) flat.push({ ...n, displayTitle: (n as any).titleStr || (typeof n.title === 'string' ? n.title : '') });
      if (n.children?.length) flat = [...flat, ...flattenTree(n.children)];
    });
    return flat;
  };

  const filterText = storyFilter.trim().toLowerCase();
  // The list is sorted by title, because the folder is shown on a second line of each row.
  const storyList = flattenTree(storyTree)
    .filter(n => matchesText(n, filterText))
    .sort((a, b) => String(a.displayTitle).localeCompare(String(b.displayTitle)));
  // The favorites that are in the tree, in the order they were marked.
  const favoriteRows = React.useMemo(() => {
    const byKey = new Map(flattenTree(storyTree).map(n => [String(n.key), n]));
    return favorites.map(k => byKey.get(k)).filter(Boolean).filter(n => matchesText(n, filterText));
  }, [storyTree, favorites, filterText]); // eslint-disable-line react-hooks/exhaustive-deps
  // The tree keeps only the models that match, with the folders that hold them, all opened.
  const filteredTree = React.useMemo(() => {
    if (!filterText) return storyTree;
    const prune = (nodes: DataNode[]): DataNode[] => nodes.flatMap(n => {
      if (n.isLeaf) return matchesText(n, filterText) ? [n] : [];
      const kids = prune(n.children || []);
      return kids.length ? [{ ...n, children: kids }] : [];
    });
    return prune(storyTree);
  }, [storyTree, filterText]);
  const filteredFolders = React.useMemo(() => {
    const keys: React.Key[] = [];
    const walk = (nodes: DataNode[]) => nodes.forEach(n => { if (!n.isLeaf) { keys.push(n.key); walk(n.children || []); } });
    if (filterText) walk(filteredTree);
    return keys;
  }, [filteredTree, filterText]);
  const treeExpanded = filterText ? filteredFolders : expandedKeys;
  // the models in the order the library shows them, for a Shift click
  const shownOrder = React.useMemo(() => {
    if (storyViewMode === 'list') return storyList.map(n => String(n.key));
    const open = new Set(treeExpanded.map(String));
    const out: string[] = [];
    const walk = (nodes: DataNode[]) => nodes.forEach(n => {
      if (n.isLeaf) out.push(String(n.key));
      else if (open.has(String(n.key))) walk(n.children || []);
    });
    walk(filteredTree);
    return out;
  }, [storyViewMode, storyList, treeExpanded, filteredTree]); // eslint-disable-line react-hooks/exhaustive-deps
  const pickKey = (key: string, e: React.MouseEvent) =>
    onPick ? onPick(key, modsOf(e), shownOrder) : handleSelect([key]);

  // Builder mode: custom title renderer with checkbox for leaf nodes
  const builderTitleRender = (node: any) => {
    if (!node.isLeaf) {
      return <span data-testid={`model-tree-folder-${node.key}`} style={{ color: c.textSec }}>{node.titleStr || node.title}</span>;
    }
    const checked = checkedList.includes(node.key);
    return (
      <span
        style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}
        onClick={e => { e.stopPropagation(); toggleChecked?.(node.key); }}
      >
        <input
          type="checkbox"
          readOnly
          checked={checked}
          data-testid={`model-tree-check-${node.key}`}
          onClick={e => { e.stopPropagation(); toggleChecked?.(node.key); }}
          style={{ width: 12, height: 12, cursor: 'pointer', accentColor: c.primary, flexShrink: 0 }}
        />
        <span style={{ color: checked ? c.primary : c.text }}>
          {node.titleStr || node.title}
        </span>
      </span>
    );
  };

  // Normal mode title render
  const normalTitleRender = (node: any) => {
    if (!node.isLeaf) {
      return (
        <span
          data-testid={`model-tree-folder-${node.key}`}
          style={{ display: 'flex', alignItems: 'center', gap: 4 }}
          onClick={() => setExpandedKeys(prev => {
            const next = new Set(prev);
            if (next.has(node.key)) next.delete(node.key); else next.add(node.key);
            return [...next];
          })}
        >
          <FolderOutlined style={{ fontSize: 12, color: isDarkMode ? '#6b9e6b' : '#4a7c4a', flexShrink: 0 }} />
          <span style={{ fontWeight: 600, color: c.textSec, fontSize: 'calc(var(--lm-font-size, 14px) * 0.9286)' }}>
            {node.titleStr || node.title}
          </span>
        </span>
      );
    }
    const isSelected = node.key === selectedKey || (multiCheckedKeys.length > 1 && multiCheckedKeys.includes(String(node.key)));
    const isRunning = node.key === runningModelKey;
    const hasSession = sessionKeys.has(node.key);
    return (
      <span data-testid={`model-tree-leaf-${node.key}`} style={{ display: 'flex', alignItems: 'center' }}>
        <span style={{ position: 'relative', fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)' }}>
          {isRunning && (
            <Tooltip title={t('sim.tree.running_tip')}>
              <span
                onClick={e => { e.stopPropagation(); onNavigateToRunning?.(); }}
                style={{ position: 'absolute', right: '100%', top: '50%', transform: 'translateY(-50%)',
                  paddingRight: 4, display: 'inline-flex', alignItems: 'center', gap: 1,
                  cursor: 'pointer', whiteSpace: 'nowrap' }}
              >
                <CaretRightFilled className="lm-running-arrow"  style={{ fontSize: '1em', color: c.primary }} />
                <CaretRightFilled className="lm-running-arrow2" style={{ fontSize: '1em', color: c.primary }} />
              </span>
            </Tooltip>
          )}
          <span style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
            <span style={{ color: isSelected ? c.text : c.textSec }}>
              {node.titleStr || node.title}
            </span>
            {hasSession && (
              <span style={{ color: c.primary, fontSize: '0.75em', fontStyle: 'italic', lineHeight: 1, flexShrink: 0 }}>{t('sim.tree.edited')}</span>
            )}
          </span>
        </span>
        <FavStar modelKey={String(node.key)} on={favSet.has(String(node.key))} c={c} t={t} />
      </span>
    );
  };

  return (
    <>
    <style>{`
      @keyframes lm-arrow-run {
        0%, 100% { transform: translateX(0); opacity: 1; }
        50% { transform: translateX(3px); opacity: 0.4; }
      }
      .lm-running-arrow  { animation: lm-arrow-run 0.8s ease-in-out infinite; }
      .lm-running-arrow2 { animation: lm-arrow-run 0.8s ease-in-out 0.25s infinite; }
      .lm-fav { opacity: 0; }
      .lm-fav.lm-fav-on, .ant-tree-treenode:hover .lm-fav, .lm-model-row:hover .lm-fav { opacity: 1; }
    `}</style>
    <div style={{
      ...(width !== undefined ? { width, flexShrink: 0, borderRight: `1px solid ${c.border}` } : { flex: 1, minWidth: 0, height: '100%' }),
      background: c.panel,
      display: 'flex', flexDirection: 'column',
      overflow: 'hidden',
    }}>
      {/* Header */}
      <div style={{
        height: SECTION_H, flexShrink: 0,
        display: 'flex', alignItems: 'center', gap: 6,
        padding: '0 10px',
        background: c.sectionHd,
        borderBottom: `1px solid ${c.border}`,
      }}>
        <span style={{ flex: 1, fontWeight: 600, color: c.text }}>
          {t('sim.scene.header')} ({total})
        </span>

        {builderMode ? (
          <>
            <Tooltip title={t('sim.tree.new_file')}>
              <Button size="small" type="text" icon={<PlusOutlined />}
                onClick={onNewFile}
                style={{ color: c.primary, padding: '0 4px' }}
              />
            </Tooltip>
            <Tooltip title={t('sim.tree.upload_yaml')}>
              <Button size="small" type="text" icon={<UploadOutlined />}
                onClick={onBuilderUpload}
                style={{ color: c.primary, padding: '0 4px' }}
              />
            </Tooltip>
            <Tooltip title={
              scsMode ? t('sim.tree.split_scs_disabled')
                : builderCheckedFiles.length === 1 ? t('sim.tree.split_file') : t('sim.tree.select_one_file')
            }>
              <Button size="small" type="text" icon={<ScissorOutlined />} loading={splitting}
                onClick={onSplitFile}
                disabled={scsMode || builderCheckedFiles.length !== 1}
                style={{ color: (!scsMode && builderCheckedFiles.length === 1) ? c.primary : c.textMute, padding: '0 4px' }}
              />
            </Tooltip>
          </>
        ) : multiSelectMode ? (
          <>
            {onTogglePickMany && (
              <Tooltip title={t('sim.tree.pick_many')}>
                <Button size="small" type="text" icon={<CheckSquareOutlined />} data-testid="model-tree-pick-many"
                  aria-pressed={pickMany} onClick={onTogglePickMany}
                  style={{ color: pickMany ? c.primary : c.textMute, padding: '0 3px' }} />
              </Tooltip>
            )}
            <span style={{ color: c.textMute, fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)' }}>
              {t('sim.tree.multi_ticked', { n: multiCheckedKeys.length })}
            </span>
            <Tooltip title={t('sim.tree.multi_clear')}>
              <Button size="small" type="text" icon={<CloseCircleOutlined />}
                data-testid="model-tree-multi-clear"
                disabled={multiCheckedKeys.length === 0}
                onClick={onClearMultiChecked}
                style={{ color: c.textMute, padding: '0 3px' }}
              />
            </Tooltip>
          </>
        ) : (
          <>
            {onTogglePickMany && (
              <Tooltip title={t('sim.tree.pick_many')}>
                <Button size="small" type="text" icon={<CheckSquareOutlined />} data-testid="model-tree-pick-many"
                  aria-pressed={pickMany} onClick={onTogglePickMany}
                  style={{ color: pickMany ? c.primary : c.textMute, padding: '0 3px' }} />
              </Tooltip>
            )}
            <Tooltip title={t('sim.tree.import_yaml')}>
              <Button size="small" type="text" icon={<UploadOutlined />}
                onClick={onImportFile}
                style={{ color: c.textMute, padding: '0 3px' }}
              />
            </Tooltip>
            {selectedKey && (
              <Tooltip title={t('sim.tree.reload_yaml')}>
                <Button
                  size="small" type="text" icon={<ReloadOutlined />}
                  disabled={treeLoading}
                  onClick={e => { e.stopPropagation(); onReloadModel?.(); }}
                  style={{ color: c.textMute, padding: '0 3px' }}
                />
              </Tooltip>
            )}
            <Tooltip title={t('sim.tree.edit_library')}>
              <Button size="small" type="text" icon={<EditOutlined />}
                data-testid="model-library-edit"
                onClick={onOpenBuilder}
                style={{ color: c.textMute, padding: '0 3px' }}
              />
            </Tooltip>
          </>
        )}
      </div>

      <div style={{ flex: 1, overflowY: 'auto', padding: '6px 8px' }}>
        {/* Favorites */}
        {favoriteRows.length > 0 && (
          <div data-testid="model-favorites" style={{ marginBottom: 8 }}>
            <div style={{ padding: '2px 4px 4px', fontSize: 'calc(var(--lm-font-size, 14px) * 0.7143)', color: c.textMute, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
              {t('sim.tree.favorites')}
            </div>
            {favoriteRows.map((m: any) => {
              const key = String(m.key);
              const ticked = checkedList.includes(key);
              const isSel = !checkboxMode && selectedKey === key;
              return (
                <div key={key} className="lm-model-row" data-testid={`model-favorite-row-${key}`}
                  onClick={e => (checkboxMode ? toggleChecked?.(key) : pickKey(key, e))}
                  style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '2px 6px', borderRadius: 4, cursor: 'pointer',
                    background: isSel ? c.rowHover : 'transparent' }}>
                  {checkboxMode && (
                    <input type="checkbox" readOnly checked={ticked}
                      style={{ width: 12, height: 12, cursor: 'pointer', accentColor: c.primary, flexShrink: 0 }} />
                  )}
                  <span title={folderOf(key)} style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)', color: ticked || isSel ? c.primary : c.text }}>
                    {m.displayTitle}
                  </span>
                  <FavStar modelKey={key} on c={c} t={t} />
                </div>
              );
            })}
            <div style={{ borderBottom: `1px solid ${c.border}`, margin: '6px 0' }} />
          </div>
        )}
        {/* Session imports section */}
        {sessionModels.length > 0 && (
          <div style={{ marginBottom: 8 }}>
            <div style={{ display: 'flex', alignItems: 'center', padding: '2px 4px 4px', gap: 4 }}>
              <span style={{ flex: 1, fontSize: 'calc(var(--lm-font-size, 14px) * 0.7143)', color: c.textMute, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
                {t('sim.tree.session_label')}
              </span>
              <Tooltip title={t('sim.tree.session_persist')}>
                <span style={{ fontSize: 'calc(var(--lm-font-size, 14px) * 0.7143)', color: c.textMute, cursor: 'default' }}>💾</span>
              </Tooltip>
            </div>
            {sessionModels.map(m => {
              const isSel = selectedKey === m.key;
              const isRunning = m.key === runningModelKey;
              return (
              <div key={m.key}
                onClick={() => onSelectSessionModel?.(m)}
                style={{ display: 'flex', alignItems: 'center', padding: '3px 6px', borderRadius: 4,
                  cursor: 'pointer',
                  background: isSel ? (isDarkMode ? '#1a3a22' : '#f0faf0') : 'transparent' }}>
                {builderMode && (
                  <input type="checkbox" readOnly
                    checked={builderCheckedFiles.includes(m.key)}
                    onClick={e => { e.stopPropagation(); onToggleBuilderFile?.(m.key); }}
                    style={{ width: 12, height: 12, cursor: 'pointer', accentColor: c.primary, flexShrink: 0, marginRight: 4 }}
                  />
                )}
                <span style={{ flex: 1, position: 'relative', fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)', minWidth: 0 }}>
                  {!builderMode && isRunning && (
                    <Tooltip title={t('sim.tree.running_tip')}>
                      <span
                        onClick={e => { e.stopPropagation(); onNavigateToRunning?.(); }}
                        style={{ position: 'absolute', right: '100%', top: '50%', transform: 'translateY(-50%)',
                          paddingRight: 4, display: 'inline-flex', alignItems: 'center', gap: 1,
                          cursor: 'pointer', whiteSpace: 'nowrap' }}
                      >
                        <CaretRightFilled className="lm-running-arrow"  style={{ fontSize: '1em', color: c.primary }} />
                        <CaretRightFilled className="lm-running-arrow2" style={{ fontSize: '1em', color: c.primary }} />
                      </span>
                    </Tooltip>
                  )}
                  <span style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                    color: isSel ? c.primary : c.text }}>
                    {m.title}
                  </span>
                </span>
                <Tooltip title={t('sim.tree.session_remove')}>
                  <Button size="small" type="text" icon={<CloseCircleOutlined />}
                    data-testid={`model-tree-session-remove-${m.key}`}
                    onClick={e => { e.stopPropagation(); onClearSessionModel?.(m.key); }}
                    style={{ color: c.textMute, padding: '0 3px', flexShrink: 0 }} />
                </Tooltip>
              </div>
              );
            })}
            <div style={{ borderBottom: `1px solid ${c.border}`, margin: '6px 0' }} />
          </div>
        )}
        {filterLabel !== null && (
          <div data-testid="model-tree-plugin-filter" style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6, padding: '3px 6px',
            border: `1px solid ${c.primary}`, borderRadius: 4, fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)', color: c.text }}>
            <FilterOutlined style={{ color: c.primary }} />
            <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {t('sim.tree.filtered', { label: filterLabel, n: filterCount })}
            </span>
            <Tooltip title={t('sim.tree.filter_clear')}>
              <Button size="small" type="text" icon={<CloseCircleOutlined />} onClick={onClearFilter}
                data-testid="model-tree-plugin-filter-clear" style={{ color: c.textMute, padding: '0 3px' }} />
            </Tooltip>
          </div>
        )}
        <div style={{ display: 'flex', alignItems: 'center', gap: 4, marginBottom: 6 }}>
          <Input size="small" placeholder={t('sim.scene.search')} value={storyFilter}
            onChange={e => setStoryFilter(e.target.value)}
            prefix={<FilterOutlined style={{ color: c.textMute }} />}
            style={{ flex: 1 }} />
          {(
            <Tooltip title={storyViewMode === 'tree' ? t('sim.scene.toggle_list') : t('sim.scene.toggle_tree')}>
              <Button size="small" type="text"
                icon={storyViewMode === 'tree' ? <UnorderedListOutlined /> : <ClusterOutlined />}
                onClick={() => setStoryViewMode(storyViewMode === 'tree' ? 'list' : 'tree')}
                style={{ color: c.textMute, padding: '0 3px' }} />
            </Tooltip>
          )}
        </div>

        {filterText && (
          <div data-testid="model-tree-match-count" style={{ marginBottom: 6, color: c.textMute, fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)' }}>
            {t('sim.scene.matches', { n: storyList.length })}
          </div>
        )}

        <div>
          <Spin spinning={treeLoading} indicator={<LoadingOutlined />}>
            {filterText && storyList.length === 0 ? (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('sim.scene.no_scenarios')} style={{ marginTop: 16 }} />
            ) : storyViewMode === 'tree' ? (
              checkboxMode ? (
                <Tree
                  expandedKeys={treeExpanded}
                  onExpand={setExpandedKeys}
                  selectedKeys={[]}
                  treeData={filteredTree}
                  titleRender={builderTitleRender}
                />
              ) : (
                <Tree expandedKeys={treeExpanded} onExpand={setExpandedKeys}
                  multiple
                  selectedKeys={multiCheckedKeys.length > 1 ? multiCheckedKeys : selectedKey ? [selectedKey] : []}
                  onClick={(e, node) => { if (node.isLeaf) pickKey(String(node.key), e as React.MouseEvent); }}
                  treeData={filteredTree}
                  titleRender={normalTitleRender}
                />
              )
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                {storyList.length === 0
                  ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={t('sim.scene.no_scenarios')} style={{ marginTop: 16 }} />
                  : storyList.map((m: any) => {
                      const isSelected = selectedKey === m.key || (multiCheckedKeys.length > 1 && multiCheckedKeys.includes(String(m.key)));
                      const isRunning = m.key === runningModelKey;
                      return (
                      <div key={m.key} className="lm-model-row"
                        data-testid={`model-tree-row-${m.key}`}
                        onClick={e => (checkboxMode ? toggleChecked?.(m.key) : pickKey(String(m.key), e))}
                        style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '4px 8px', borderRadius: 4,
                          cursor: 'pointer',
                          background: isSelected && !checkboxMode ? c.rowHover : 'transparent', color: c.text }}>
                        {checkboxMode && (
                          <input type="checkbox" readOnly checked={checkedList.includes(m.key)}
                            data-testid={`model-tree-check-${m.key}`}
                            style={{ width: 12, height: 12, cursor: 'pointer', accentColor: c.primary, flexShrink: 0 }} />
                        )}
                        <span style={{ flex: 1, position: 'relative', fontSize: 'calc(var(--lm-font-size, 14px) * 0.8571)', minWidth: 0 }}>
                          {isRunning && (
                            <Tooltip title={t('sim.tree.running_tip')}>
                              <span
                                onClick={e => { e.stopPropagation(); onNavigateToRunning?.(); }}
                                style={{ position: 'absolute', right: '100%', top: '50%', transform: 'translateY(-50%)',
                                  paddingRight: 4, display: 'inline-flex', alignItems: 'center', gap: 1,
                                  cursor: 'pointer', whiteSpace: 'nowrap' }}
                              >
                                <CaretRightFilled className="lm-running-arrow"  style={{ fontSize: '1em', color: c.primary }} />
                                <CaretRightFilled className="lm-running-arrow2" style={{ fontSize: '1em', color: c.primary }} />
                              </span>
                            </Tooltip>
                          )}
                          <span style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                            color: checkboxMode && checkedList.includes(m.key) ? c.primary : c.text }}>{m.displayTitle}</span>
                          <span style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                            color: c.textMute, fontSize: '0.8em' }}>{folderOf(m.key)}</span>
                        </span>
                        {!checkboxMode && <FavStar modelKey={String(m.key)} on={favSet.has(String(m.key))} c={c} t={t} />}
                      </div>
                    );
                  })
                }
              </div>
            )}
          </Spin>
        </div>
      </div>
    </div>
    </>
  );
};

export default SimModelTree;
