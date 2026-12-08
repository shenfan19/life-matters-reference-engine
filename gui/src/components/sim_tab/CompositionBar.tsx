// CompositionBar.tsx — the bar under the model toolbar while the project has a composition open (ADR 0174).
//
// The members in import order, dragged into another order or taken out by their cross; for the simulation settings,
// the plans and the optimization block, the member each comes from; the conflicts between the members; and the
// button that saves the composition as a scenario file.

import { useState } from 'react';
import { Button, Input, Modal, Select, Tooltip, message } from 'antd';
import { CloseOutlined, SaveOutlined, WarningOutlined, StopOutlined } from '@ant-design/icons';
import { BLOCKS, memberName, type Block, type CompositionInfo } from '../../core/composition';
import { API_BASE } from './simUtils';

interface Props {
  info: CompositionInfo;
  // the composition as data, written as the scenario file
  raw: unknown;
  onReorder: (members: string[]) => void;
  onRemove: (key: string) => void;
  onSource: (block: Block, value: string) => void;
  // the library is read-only on the online demo; the scenario file is downloaded there
  scsMode: boolean;
  onSaved: () => void;
  t: (key: string, params?: Record<string, string | number>) => string;
  c: Record<string, string>;
}

const NONE = '__none__';

export function CompositionBar({ info, raw, onReorder, onRemove, onSource, scsMode, onSaved, t, c }: Props) {
  const [drag, setDrag] = useState<string | null>(null);
  const [saveOpen, setSaveOpen] = useState(false);
  const [savePath, setSavePath] = useState('');
  const { members, blocks, taken, sharedWrites, typeMismatch } = info;

  const moveBefore = (key: string, before: string) => {
    if (key === before) return;
    const rest = members.filter(m => m !== key);
    rest.splice(rest.indexOf(before), 0, key);
    onReorder(rest);
  };

  const download = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([info.yamlText], { type: 'text/yaml' }));
    a.download = `${members.map(memberName).join('_').slice(0, 80)}.yaml`;
    a.click();
  };
  const save = async () => {
    const path = savePath.trim();
    if (!path) return;
    const r = await fetch(`${API_BASE}/save-file`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path, content: raw }),
    }).then(x => x.json()).catch(e => ({ success: false, detail: String(e) }));
    if (!r.success) { message.error(`${t('sim.combo.save_failed')}: ${r.detail ?? r.error ?? ''}`); return; }
    message.success(t('sim.combo.saved', { path: r.data?.path ?? path }));
    setSaveOpen(false);
    onSaved();
  };

  const sourceSelect = (block: Block) => {
    const options = members.filter(m => blocks[m]?.[block]).map(m => ({ value: m, label: memberName(m) }));
    return (
      <span key={block} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, color: c.textSec, whiteSpace: 'nowrap' }}>
        {t(`sim.combo.from_${block}`)}
        <Select size="small" data-testid={`combo-source-${block}`} style={{ minWidth: 140 }} popupMatchSelectWidth={false}
          value={taken[block] ?? NONE}
          onChange={v => onSource(block, v === NONE ? '' : v)}
          options={[...options, { value: NONE, label: t('sim.combo.none') }]} />
      </span>
    );
  };

  return (
    <div data-testid="composition-bar" style={{ width: '100%', flexShrink: 0, display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, padding: '4px 10px', borderBottom: `1px solid ${c.border}`, background: c.panel }}>
      <span style={{ display: 'inline-flex', flexWrap: 'wrap', gap: 4 }}>
        {members.map(m => (
          <span key={m} draggable data-testid={`combo-member-${m}`} title={m}
            onDragStart={e => { setDrag(m); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', m); }}
            onDragOver={e => { if (drag && drag !== m) e.preventDefault(); }}
            onDrop={e => { e.preventDefault(); if (drag) moveBefore(drag, m); setDrag(null); }}
            onDragEnd={() => setDrag(null)}
            style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '0 4px 0 8px', height: 22, borderRadius: 3, cursor: 'grab',
              border: `1px solid ${c.border}`, background: c.bg, color: c.text, opacity: drag === m ? 0.4 : 1 }}>
            {memberName(m)}
            <CloseOutlined data-testid={`combo-remove-${m}`} onClick={() => onRemove(m)} style={{ fontSize: 10, color: c.textMute, cursor: 'pointer' }} />
          </span>
        ))}
      </span>
      <span style={{ width: 1, height: 16, background: c.border }} />
      {BLOCKS.map(sourceSelect)}
      {typeMismatch.length > 0 && (
        <Tooltip title={typeMismatch.map(m => `${m.variable}: ${Object.entries(m.types).map(([k, v]) => `${memberName(k)} ${v}`).join(', ')}`).join('\n')}>
          <span data-testid="combo-type-mismatch" style={{ color: '#d9363e', whiteSpace: 'nowrap' }}>
            <StopOutlined /> {t('sim.combo.type_mismatch', { n: typeMismatch.length })}
          </span>
        </Tooltip>
      )}
      {sharedWrites.length > 0 && (
        <Tooltip title={sharedWrites.map(w => `${w.variable}: ${w.files.join(', ')}`).join('\n')}>
          <span data-testid="combo-shared-writes" style={{ color: '#d4a017', whiteSpace: 'nowrap' }}>
            <WarningOutlined /> {t('sim.combo.shared_writes', { n: sharedWrites.length })}
          </span>
        </Tooltip>
      )}
      <span style={{ flex: 1 }} />
      <Button size="small" icon={<SaveOutlined />} data-testid="combo-save"
        onClick={() => { if (scsMode) download(); else { setSavePath(`temp/${members.map(memberName).join('__').slice(0, 80)}.yaml`); setSaveOpen(true); } }}>
        {t('sim.combo.save')}
      </Button>
      <Modal open={saveOpen} title={t('sim.combo.save')} okText={t('sim.combo.save_ok')} cancelText={t('sim.control.cancel')}
        onOk={save} onCancel={() => setSaveOpen(false)}>
        <div style={{ marginBottom: 4, color: c.textSec }}>{t('sim.modal.new_path')}</div>
        <Input data-testid="combo-save-path" value={savePath} onChange={e => setSavePath(e.target.value)} style={{ fontFamily: 'monospace' }} onPressEnter={save} />
      </Modal>
    </div>
  );
}
