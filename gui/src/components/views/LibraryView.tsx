// gui/src/components/views/LibraryView.tsx
// The model library as a page of the project: the tree or list of every model, the favorites, the models imported
// in this session, and the tools of the model editor. It is usually shown beside the main page, and it is always
// beside the model editor, whose files are ticked here.

import React, { useContext } from 'react';
import { DatabaseOutlined } from '@ant-design/icons';
import SimModelTree from '../sim_tab/SimModelTree';
import { ModelLibraryContext } from '../Simulator/libraryContext';
import type { ViewDef } from './api';
import type { Core } from '../Simulator/useCore';

const LibraryView: React.FC<{ core: Core }> = () => {
  const props = useContext(ModelLibraryContext);
  return props ? <SimModelTree {...props} /> : null;
};

export const view: ViewDef = {
  id: 'library', labelKey: 'sim.tab.library', descKey: 'sim.page_desc.library', order: 5, component: LibraryView,
  icon: <DatabaseOutlined />,
};
