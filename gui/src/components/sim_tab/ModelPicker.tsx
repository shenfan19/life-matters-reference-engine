// ModelPicker.tsx — the model of the project, at the left of the model toolbar. A click opens a list to choose another
// model without the library page: the favorites, the models and compositions this project opened, the last first, and,
// once something is typed, every model whose title or path holds it. A composition comes back with its members in the
// order and with the sources it was last used with. An entry of the history has a cross that takes it out.

import { useMemo, useState } from 'react';
import { Input, Popover } from 'antd';
import { CloseOutlined, DownOutlined, SearchOutlined, StarFilled } from '@ant-design/icons';
import type { DataNode } from '../../types';
import { useFavorites } from '../../core/favorites';
import { memberName, recentKey, type Recent } from '../../core/composition';

interface Props {
  tree: DataNode[];
  selectedKey: string | null;
  title: string | null;
  // the models and compositions the project opened, the last first
  history: Recent[];
  onPick: (entry: Recent) => void;
  // takes an entry out of the history, by its key
  onForget: (key: string) => void;
  t: (key: string, params?: Record<string, string | number>) => string;
  c: Record<string, string>;
}

interface Leaf { key: string; title: string; folder: string }
// a row of the list: a model, or a composition with its members
interface Row extends Leaf { entry: Recent }

// the most rows a search shows; typing more narrows it
const MAX_MATCHES = 50;

function leavesOf(nodes: DataNode[]): Map<string, Leaf> {
  const out = new Map<string, Leaf>();
  const walk = (ns: DataNode[]) => ns.forEach((n: any) => {
    if (n.isLeaf) {
      const key = String(n.key);
      out.set(key, { key, title: n.titleStr || String(n.title), folder: key.split('/').slice(0, -1).join(' › ') });
    }
    if (n.children?.length) walk(n.children);
  });
  walk(nodes);
  return out;
}

export function ModelPicker({ tree, selectedKey, title, history, onPick, onForget, t, c }: Props) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState('');
  const favorites = useFavorites();
  const leaves = useMemo(() => leavesOf(tree), [tree]);

  const q = text.trim().toLowerCase();
  const pick = (row: Row) => { setOpen(false); setText(''); if (row.key !== selectedKey) onPick(row.entry); };
  const asRow = (l: Leaf): Row => ({ ...l, entry: { members: [l.key], sources: {} } });
  const known = (keys: string[]) => keys.map(k => leaves.get(k)).filter((l): l is Leaf => !!l).map(asRow);
  // an entry of the history whose models are all still in the library
  const historyRows: Row[] = history
    .filter(r => r.members.every(m => leaves.has(m)))
    .filter(r => r.members.length >= 2 || !favorites.includes(r.members[0]))
    .map(r => r.members.length >= 2
      ? { key: recentKey(r), entry: r, title: r.members.map(m => leaves.get(m)?.title ?? memberName(m)).join(' + '), folder: t('sim.picker.composition', { n: r.members.length }) }
      : asRow(leaves.get(r.members[0])!));
  const sections: { label: string; rows: Row[]; forget?: boolean }[] = q
    ? [{
        label: t('sim.picker.matches'),
        rows: [...leaves.values()]
          .filter(l => l.title.toLowerCase().includes(q) || l.key.toLowerCase().includes(q))
          .sort((a, b) => a.title.localeCompare(b.title))
          .slice(0, MAX_MATCHES)
          .map(asRow),
      }]
    : [
        { label: t('sim.tree.favorites'), rows: known(favorites) },
        { label: t('sim.picker.opened'), rows: historyRows, forget: true },
      ];

  const content = (
    <div data-testid="model-picker-list" style={{ width: 340, display: 'flex', flexDirection: 'column', gap: 6 }}>
      <Input size="small" allowClear autoFocus value={text} onChange={e => setText(e.target.value)}
        placeholder={t('sim.scene.search')} prefix={<SearchOutlined style={{ color: c.textMute }} />}
        data-testid="model-picker-search"
        onPressEnter={() => { const first = sections.find(s => s.rows.length)?.rows[0]; if (first) pick(first); }} />
      <div style={{ maxHeight: 360, overflowY: 'auto' }}>
        {sections.every(s => s.rows.length === 0) && (
          <div style={{ padding: '8px 4px', color: c.textMute }}>{q ? t('sim.scene.no_scenarios') : t('sim.picker.empty')}</div>
        )}
        {sections.filter(s => s.rows.length).map(s => (
          <div key={s.label} style={{ marginBottom: 4 }}>
            <div style={{ padding: '2px 4px', fontSize: '0.75em', color: c.textMute, textTransform: 'uppercase', letterSpacing: '0.06em' }}>{s.label}</div>
            {s.rows.map(l => (
              <div key={l.key} data-testid={`model-picker-row-${l.key}`} onClick={() => pick(l)}
                style={{ display: 'flex', alignItems: 'baseline', gap: 8, padding: '2px 6px', borderRadius: 3, cursor: 'pointer',
                  background: l.key === selectedKey ? c.rowHover : 'transparent' }}
                onMouseEnter={e => { e.currentTarget.style.background = c.rowHover; }}
                onMouseLeave={e => { e.currentTarget.style.background = l.key === selectedKey ? c.rowHover : 'transparent'; }}>
                <span title={l.title} style={{ minWidth: 0, color: c.text, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{l.title}</span>
                <span style={{ flex: '0 0 auto', maxWidth: '45%', marginLeft: 'auto', color: c.textMute, fontSize: '0.8em', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', textAlign: 'right' }}>{l.folder}</span>
                {s.forget && (
                  <CloseOutlined data-testid={`model-picker-forget-${l.key}`} title={t('sim.picker.forget')}
                    onClick={e => { e.stopPropagation(); onForget(l.key); }}
                    style={{ flexShrink: 0, alignSelf: 'center', fontSize: 10, color: c.textMute, cursor: 'pointer', padding: 2 }} />
                )}
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );

  return (
    <Popover open={open} onOpenChange={v => { setOpen(v); if (!v) setText(''); }} trigger="click" placement="bottomLeft"
      content={content} arrow={false}>
      <button data-testid="model-picker" title={selectedKey ?? undefined}
        style={{ display: 'flex', alignItems: 'center', gap: 6, maxWidth: 280, height: 24, padding: '0 8px', cursor: 'pointer',
          border: `1px solid ${c.border}`, borderRadius: 4, background: c.bg, color: c.text, font: 'inherit' }}>
        {selectedKey && favorites.includes(selectedKey) && <StarFilled style={{ color: '#d4a017', fontSize: '0.85em' }} />}
        <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 600 }}>
          {title ?? t('sim.picker.none')}
        </span>
        <DownOutlined style={{ fontSize: '0.7em', color: c.textMute }} />
      </button>
    </Popover>
  );
}
