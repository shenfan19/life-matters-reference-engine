// favorites.ts — the models the user marked with a star. One list for the whole browser, shared by every project,
// kept under lm_favorite_models. Like the language it is a choice of the user, not interface state, so it is never
// set aside after a load that did not settle (savedState.ts).

import { useSyncExternalStore } from 'react';

export const FAVORITES_KEY = 'lm_favorite_models';

function read(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(FAVORITES_KEY) || '[]');
    return Array.isArray(v) ? v.filter((k): k is string => typeof k === 'string') : [];
  } catch { return []; }
}

let current: string[] = read();
const listeners = new Set<() => void>();

function set(next: string[]) {
  current = next;
  try { localStorage.setItem(FAVORITES_KEY, JSON.stringify(next)); } catch { /* storage full: kept for this page only */ }
  listeners.forEach(fn => fn());
}

export function toggleFavorite(key: string) {
  set(current.includes(key) ? current.filter(k => k !== key) : [...current, key]);
}

function subscribe(fn: () => void) {
  listeners.add(fn);
  // another browser tab changed the list
  const onStorage = (e: StorageEvent) => { if (e.key === FAVORITES_KEY) { current = read(); fn(); } };
  window.addEventListener('storage', onStorage);
  return () => { listeners.delete(fn); window.removeEventListener('storage', onStorage); };
}

// The keys of the favorite models, in the order they were marked.
export function useFavorites(): string[] {
  return useSyncExternalStore(subscribe, () => current);
}

// for tests: read the list again from storage
export function reloadFavorites() { current = read(); listeners.forEach(fn => fn()); }
