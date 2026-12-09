// gui/src/components/views/BuilderView.tsx
// The model editor (ADR 0175). Like every other page it shows the models the project has selected, under the same
// model toolbar: one card for a model, one card for each member of a composition, whose bar saves the composition as
// a scenario file. It has no list of models of its own. The tools on the right of the toolbar create a model file,
// upload one into the session, and split the selected file into its parts.

import React from 'react';
import { Button, Tooltip } from 'antd';
import { BuildOutlined, PlusOutlined, ScissorOutlined, UploadOutlined } from '@ant-design/icons';
import FileEditor from '../FileEditor';
import type { ViewDef } from './api';
import type { Core } from '../Simulator/useCore';
import { modelToolbarOf } from './toolbars';

const BuilderView: React.FC<{ core: Core }> = ({ core }) => {
  const {
    isDarkMode, c, t, scsMode, loadFileTree, loadFileContent, handleBuilderSessionUpdate, builderAutoEditKey,
    composition, members, selectedKey, setSelectedKey, setConfirmedModel, onModelSelect, sessionModels,
    setNewFileDialogOpen, builderUploadRef, handleSplit, splitting, splittable, clearSessionModel,
  } = core;
  const keys = composition.selected;
  // a model of the session is not a file: the editor is given its content
  const sessionMetas = Object.fromEntries(
    sessionModels.filter(m => keys.includes(m.key)).map(m => [m.key, m.rawContent || m.content]),
  );
  const isComposition = members.length >= 2;

  // A file saved is read again, so the other pages show it as it now is; for a composition, the composition is.
  const onSaved = (key: string) => {
    loadFileTree();
    if (selectedKey && keys.includes(key)) loadFileContent(selectedKey, { preserveTab: true });
  };
  // A file deleted leaves the selection: a composition keeps its other members, a model leaves nothing selected.
  const onDeleted = (key: string) => {
    if (key.startsWith('session/')) { clearSessionModel(key); return; }
    loadFileTree();
    if (isComposition) { composition.select(keys.filter(k => k !== key)); return; }
    setSelectedKey(null);
    setConfirmedModel(null);
    onModelSelect(null);
  };

  const tool = (title: string, icon: React.ReactNode, onClick: () => void, testId: string, disabled = false, loading = false) => (
    <Tooltip title={title}>
      <Button size="small" type="text" icon={icon} onClick={onClick} disabled={disabled} loading={loading}
        data-testid={testId} style={{ color: disabled ? c.textMute : c.primary, padding: '0 4px' }} />
    </Tooltip>
  );
  const tools = (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}>
      {tool(t('sim.tree.new_file'), <PlusOutlined />, () => setNewFileDialogOpen(true), 'editor-new-file')}
      {tool(t('sim.tree.upload_yaml'), <UploadOutlined />, () => builderUploadRef.current?.click(), 'editor-upload')}
      {tool(
        scsMode ? t('sim.tree.split_scs_disabled') : splittable ? t('sim.tree.split_file') : t('sim.tree.select_one_file'),
        <ScissorOutlined />, handleSplit, 'editor-split', scsMode || !splittable, splitting,
      )}
    </span>
  );

  return (
    <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
      {modelToolbarOf(core, tools)}
      <div style={{ flex: 1, minHeight: 0, display: 'flex', overflow: 'hidden' }}>
        <FileEditor
          isDarkMode={isDarkMode} c={c}
          scsMode={scsMode}
          controlledFiles={keys}
          onSaved={onSaved}
          onDeleted={onDeleted}
          // a member closed leaves the composition; a single model stays, it is what the project has open
          onUncheckedFile={isComposition ? key => composition.select(keys.filter(k => k !== key)) : undefined}
          preloadedMetas={sessionMetas}
          onSessionModelUpdate={(key, content) => {
            const model = handleBuilderSessionUpdate(key, content);
            if (key === selectedKey) { setConfirmedModel(model); onModelSelect(model); }
          }}
          autoEditKey={builderAutoEditKey}
        />
      </div>
    </div>
  );
};

export const view: ViewDef = {
  id: 'builder', labelKey: 'sim.builder.label', descKey: 'sim.page_desc.builder', order: 40, component: BuilderView,
  icon: <BuildOutlined />,
};
