// savedState.ts — the interface state the engine keeps in the browser, and the way back when it goes bad.
//
// The GUI restores the last model, the open folders, every model's regimens and optimization results and a few
// preferences from localStorage. Values written by an older version, cut short by a full quota or left by a bug can
// break that restore, and because the same values are read again on every load, a reload does not help.
// Two things keep the GUI usable:
//   - every reader checks the shape of what it reads (readJsonObject here, normalizeSession in useSession);
//   - a load that did not settle is noticed by the next one, which sets the saved state aside and starts clean.
//     The user can bring it back from a notice, and the error screen offers the same reset.
// Language and font size are not interface state and are never set aside.

// Every key holding interface state. A new key that holds restored state belongs here. The state of each project
// is under keys that start with PROJECT_STATE_PREFIX, see projectStore.ts; they are found by that prefix.
export const INTERFACE_STATE_KEYS = [
  'lm_workbench',           // the projects, their names and how their tabs are laid out
  'sim_persist',            // 1.x: last model, layout, last simulation curves (moved into the first project)
  'lm_model_sessions',      // 1.x: per model regimens and results (moved into the first project)
  'lm_session_imports',     // models imported for this browser only
  'sim_prefs',              // theme, mode, open folders
  'lm_sim_auto_save_local',
  'lm_rail_order', 'lm_rail_hidden',   // 1.x: order and hidden buttons of the view rail (moved into the first project)
  'lm_solver',
];

const PROJECT_STATE_PREFIX = 'lm_p:';
const BACKUP_PREFIX = 'lm_set_aside:';

function storedKeys(): string[] {
  const out: string[] = [];
  try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k !== null) out.push(k); } } catch { /* none */ }
  return out;
}

// The keys of interface state that are in storage now, the fixed ones and those of every project.
function interfaceKeys(): string[] {
  return [...INTERFACE_STATE_KEYS, ...storedKeys().filter(k => k.startsWith(PROJECT_STATE_PREFIX))];
}

// The keys that were set aside, without the backup prefix.
function setAsideKeys(): string[] {
  return storedKeys().filter(k => k.startsWith(BACKUP_PREFIX)).map(k => k.slice(BACKUP_PREFIX.length));
}
const BOOT_KEY = 'lm_boot_pending';
// Set when state is set aside, so the next drawn page tells the user once.
const NOTICE_KEY = 'lm_set_aside_notice';
// A load counts as settled when the page answers this long after it starts.
const SETTLE_MS = 3000;
// A pending mark older than this was left by a load that hung or crashed. Younger marks come from another tab
// that is still starting, or from a reload of a hung page within a few seconds; the mark keeps its first time,
// so repeated quick reloads of a hung page still trip it.
const STALE_MS = 8000;

// JSON.parse of a stored key, kept only if it is a plain object; anything else counts as nothing stored.
export function readJsonObject(key: string): Record<string, any> | null {
  try {
    const v = JSON.parse(localStorage.getItem(key) || 'null');
    return v && typeof v === 'object' && !Array.isArray(v) ? v : null;
  } catch { return null; }
}

export const isStringArray = (v: unknown): v is string[] => Array.isArray(v) && v.every(x => typeof x === 'string');

// Moves the interface state under BACKUP_PREFIX. A key that does not fit in the quota a second time is dropped.
// State already set aside is kept: what was set aside first is what the user had before the trouble began.
export function setAsideInterfaceState(): void {
  const keepOlder = hasSetAsideState();
  for (const key of interfaceKeys()) {
    const v = localStorage.getItem(key);
    if (v === null) continue;
    localStorage.removeItem(key);
    if (keepOlder) continue;
    try { localStorage.setItem(BACKUP_PREFIX + key, v); } catch { /* too large to keep twice */ }
  }
  try { localStorage.setItem(NOTICE_KEY, '1'); } catch { /* the notice is just not shown */ }
}

// True once after state was set aside; the caller shows the notice.
export function takeSetAsideNotice(): boolean {
  const on = localStorage.getItem(NOTICE_KEY) !== null;
  localStorage.removeItem(NOTICE_KEY);
  return on && hasSetAsideState();
}

export function hasSetAsideState(): boolean {
  return setAsideKeys().length > 0;
}

export function restoreSetAsideState(): void {
  for (const key of setAsideKeys()) {
    const v = localStorage.getItem(BACKUP_PREFIX + key);
    if (v === null) continue;
    try { localStorage.setItem(key, v); } catch { /* the quota is full; the key stays set aside */ continue; }
    localStorage.removeItem(BACKUP_PREFIX + key);
  }
}

export function discardSetAsideState(): void {
  for (const key of setAsideKeys()) localStorage.removeItem(BACKUP_PREFIX + key);
}

// Called once before the app is drawn. Returns true when the previous load did not settle and the interface
// state was set aside for this one.
export function guardBoot(): boolean {
  let tripped = false;
  try {
    const pending = Number(localStorage.getItem(BOOT_KEY));
    const now = Date.now();
    if (pending && now - pending > STALE_MS) {
      setAsideInterfaceState();
      tripped = true;
    }
    if (!pending || tripped) localStorage.setItem(BOOT_KEY, String(now));
    const settle = () => { try { localStorage.removeItem(BOOT_KEY); } catch { /* storage unavailable */ } };
    setTimeout(settle, SETTLE_MS);
    // Closing or reloading a working page is not a failed load.
    window.addEventListener('pagehide', settle);
  } catch { /* storage unavailable: nothing to guard */ }
  return tripped;
}
