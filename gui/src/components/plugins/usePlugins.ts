// gui/src/components/plugins/usePlugins.ts
// Lists the bundle plugins the backend has found, in the order their manifests ask for.

import { useEffect, useState } from 'react';
import { API_BASE } from '../sim_tab/simUtils';

export interface BundlePlugin {
  id: string;
  title: string;
  // the description of the manifest, shown in the plugin library
  description: string;
  icon?: string;
  order: number;
  // ui.group: the group the plugin is listed under when a project chooses its pages; 'other' when not given
  group: string;
  // 'multi' makes the model tree show checkboxes while this plugin is open, and the page gets every checked model
  modelSelection: 'single' | 'multi';
}

export function usePlugins(): BundlePlugin[] {
  const [plugins, setPlugins] = useState<BundlePlugin[]>([]);

  useEffect(() => {
    let cancelled = false;
    fetch(`${API_BASE}/plugins`)
      .then(r => r.json())
      .then(data => {
        if (cancelled || !Array.isArray(data?.plugins)) return;
        const bundles: BundlePlugin[] = data.plugins
          .filter((m: any) => m?.ui?.type === 'bundle')
          .map((m: any) => ({
            id: m.id,
            title: m.ui.title || m.name || m.id,
            description: typeof m.description === 'string' ? m.description : '',
            icon: m.ui.icon,
            order: typeof m.ui.order === 'number' ? m.ui.order : 1000,
            group: typeof m.ui.group === 'string' && m.ui.group.trim() ? m.ui.group.trim() : 'other',
            modelSelection: m.ui.model_selection === 'multi' ? 'multi' : 'single',
          }))
          .sort((a: BundlePlugin, b: BundlePlugin) => a.order - b.order || a.title.localeCompare(b.title));
        setPlugins(bundles);
      })
      .catch(() => { /* no plugin system reachable: the strip simply stays hidden */ });
    return () => { cancelled = true; };
  }, []);

  return plugins;
}
