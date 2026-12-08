// urlRoute.ts — deep links to a model, the tab it is open on, and a bundle plugin view
//
// Five forms of link:
//   /model/<model path>/<tab>                   a model on overview, sim or opt
//   /model/<model path>/plugin/<plugin id>      a plugin view with that model selected
//   /plugin/<plugin id>                         a plugin view with no model selected
//   /composition/<tab>?m=<path>&m=<path>        a composition of models (ADR 0174), optionally with
//     &sim=<path>&plans=<path>&opt=<path>       the member each block of settings comes from ('' for none)
//   /composition/plugin/<plugin id>?m=...       a plugin view with that composition selected
// A plugin link of the first kind may end in ?m=<model path>&m=<model path> for the models selected together.
// The model path is the key the file tree uses, so it is stable and readable. The server answers
// every path with index.html (Nginx try_files, Vite dev server), so nothing but this file decides
// what a path means.

import { BLOCKS, compositionKey, type Composition, type Sources } from './composition';

export type CenterTab = 'intro' | 'simulation' | 'optimization' | 'builder' | 'library';

export type RouteTab = 'overview' | 'sim' | 'opt';

export interface PageRoute {
  // null for a plugin link that names no model
  key: string | null;
  tab: RouteTab;
  plugin: string | null;
  // models selected together, only with a plugin link of the first kind
  models: string[];
  // the composition a composition link names; its key is the key above
  composition: Composition | null;
}

// the query names of the sources of a composition
const SOURCE_PARAM: Record<typeof BLOCKS[number], string> = { simulation: 'sim', plans: 'plans', optimization: 'opt' };

const MODEL_PREFIX = '/model/';
const COMPOSITION_PREFIX = '/composition/';
const PLUGIN_PREFIX = '/plugin/';
const PLUGIN_ID = /^[A-Za-z0-9_-]+$/;

const TAB_TO_CENTER: Record<RouteTab, CenterTab> = {
  overview: 'intro',
  sim: 'simulation',
  opt: 'optimization',
};

export const routeTabToCenterTab = (tab: RouteTab): CenterTab => TAB_TO_CENTER[tab];

export const centerTabToRouteTab = (tab: CenterTab): RouteTab | null =>
  tab === 'intro' ? 'overview' : tab === 'simulation' ? 'sim' : tab === 'optimization' ? 'opt' : null;

const isModelKey = (key: string) => /\.ya?ml$/i.test(key) && !key.split('/').includes('..');

export function parseRoute(pathname: string, search = ''): PageRoute | null {
  try {
    const query = new URLSearchParams(search);
    const models = query.getAll('m').filter(isModelKey);
    if (pathname.startsWith(COMPOSITION_PREFIX)) {
      const parts = pathname.slice(COMPOSITION_PREFIX.length).split('/').filter(Boolean).map(decodeURIComponent);
      const members = [...new Set(models)];
      if (members.length < 2) return null;
      const sources: Sources = {};
      BLOCKS.forEach(b => {
        const v = query.get(SOURCE_PARAM[b]);
        if (v !== null && (v === '' || members.includes(v))) sources[b] = v;
      });
      const composition = { members, sources };
      if (parts.length === 2 && parts[0] === 'plugin' && PLUGIN_ID.test(parts[1])) {
        return { key: compositionKey(members), tab: 'overview', plugin: parts[1], models: [], composition };
      }
      if (parts.length === 1 && parts[0] in TAB_TO_CENTER) {
        return { key: compositionKey(members), tab: parts[0] as RouteTab, plugin: null, models: [], composition };
      }
      return null;
    }
    if (pathname.startsWith(PLUGIN_PREFIX)) {
      const parts = pathname.slice(PLUGIN_PREFIX.length).split('/').filter(Boolean).map(decodeURIComponent);
      if (parts.length !== 1 || !PLUGIN_ID.test(parts[0])) return null;
      return { key: null, tab: 'overview', plugin: parts[0], models, composition: null };
    }
    if (!pathname.startsWith(MODEL_PREFIX)) return null;
    const parts = pathname.slice(MODEL_PREFIX.length).split('/').filter(Boolean).map(decodeURIComponent);
    if (parts.length >= 3 && parts[parts.length - 2] === 'plugin') {
      const plugin = parts[parts.length - 1];
      const key = parts.slice(0, -2).join('/');
      if (!PLUGIN_ID.test(plugin) || !isModelKey(key)) return null;
      return { key, tab: 'overview', plugin, models, composition: null };
    }
    if (parts.length < 2) return null;
    const tab = parts[parts.length - 1] as RouteTab;
    const key = parts.slice(0, -1).join('/');
    if (!(tab in TAB_TO_CENTER) || !isModelKey(key)) return null;
    return { key, tab, plugin: null, models: [], composition: null };
  } catch {
    return null;
  }
}

const encodePath = (key: string) => key.split('/').map(encodeURIComponent).join('/');

// Models imported into the session ('session/...') exist only in the visitor's own browser, so they get no link.
// A composition is linked by its members and sources.
export function buildPath(
  key: string | null, tab: CenterTab, plugin: string | null = null, models: string[] = [],
  composition: Composition | null = null,
): string {
  if (composition && composition.members.length >= 2 && !composition.members.some(m => m.startsWith('session/'))) {
    const query = new URLSearchParams();
    composition.members.forEach(m => query.append('m', m));
    BLOCKS.forEach(b => { const v = composition.sources[b]; if (v !== undefined) query.append(SOURCE_PARAM[b], v); });
    const routeTab = centerTabToRouteTab(tab) ?? 'overview';
    return `${COMPOSITION_PREFIX}${plugin ? `plugin/${plugin}` : routeTab}?${query.toString()}`;
  }
  const linkable = key && !key.startsWith('session/') ? key : null;
  if (plugin) {
    const base = linkable ? `${MODEL_PREFIX}${encodePath(linkable)}/plugin/${plugin}` : `${PLUGIN_PREFIX}${plugin}`;
    const query = new URLSearchParams();
    models.filter(m => !m.startsWith('session/')).forEach(m => query.append('m', m));
    const qs = query.toString();
    return qs ? `${base}?${qs}` : base;
  }
  const routeTab = centerTabToRouteTab(tab);
  if (!linkable || !routeTab) return '/';
  return `${MODEL_PREFIX}${encodePath(linkable)}/${routeTab}`;
}

// The link in the address bar when the page was opened. Read once, so the restore of the previously
// selected model (kept in localStorage) yields to the link.
let initialRoute: PageRoute | null | undefined;
export function getInitialRoute(): PageRoute | null {
  if (initialRoute === undefined) initialRoute = parseRoute(window.location.pathname, window.location.search);
  return initialRoute;
}
