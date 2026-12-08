// libraryContext.ts — what the model library page shows and does. The shell of a project (Simulator/index.tsx) holds
// it, because it depends on the pages that are open: checkboxes while the model editor or a plugin that asked for
// several models is open, and the filter a plugin asked for. The library page reads it from here.

import { createContext } from 'react';
import type { SimModelTreeProps } from '../sim_tab/SimModelTree';

export const ModelLibraryContext = createContext<SimModelTreeProps | null>(null);
