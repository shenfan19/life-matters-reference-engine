/* lm-sim: runs the flat LM model of a sim pack and answers the sim contract, version 2 (README_lm_pack.md of the plugin, section 3).
   It follows LM format section 3.3 for every internal step: one pass over the equations by descending priority, a condition first,
   every write clamped to the bounds of its variable and seen by the equations after it, each equation with its own step unit.
   Inputs follow the schedule rules of the LM Reference Engine: an input that a plan controls is zero outside the windows of the plan and
   the windows that fire are added, a total is spread over the steps of its window, a level is held.

   A game speaks in the names of the model: it writes inputs by variable name and reads the output variables of the system. How a write
   is delivered, total or level, is said once by the pack, not by the caller. There is no randomness: the same init and the same steps
   give the same outputs. */
import { compile } from './expr.js';
import { RUNTIME_VERSION, CONTRACT_VERSION } from './version.js';

const UNIT_SEC = { second: 1, minute: 60, hour: 3600, day: 86400, week: 604800, month: 2592000, year: 31536000 };
const DAY_NAMES = { mon: 0, tue: 1, wed: 2, thu: 3, fri: 4, sat: 5, sun: 6 };
const TIME_CONSTANTS = { SECOND: 1, MINUTE: 60, HOUR: 3600, DAY: 86400, WEEK: 604800, MONTH: 2592000, YEAR: 31536000 };
const EPSILON = 1e-9;
const SOURCES = ['player', 'opt', 'event', 'plan'];

/* Days since 1970-01-01 of a civil date, valid for any year (no Date object, which mishandles years before 100). */
function civilDays(y, m, d) {
  y -= m <= 2 ? 1 : 0;
  const era = Math.floor(y / 400), yoe = y - era * 400;
  const doy = Math.floor((153 * (m + (m > 2 ? -3 : 9)) + 2) / 5) + d - 1;
  const doe = yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy;
  return era * 146097 + doe - 719468;
}
function civilYear(days) {
  let z = days + 719468;
  const era = Math.floor(z / 146097), doe = z - era * 146097;
  const yoe = Math.floor((doe - Math.floor(doe / 1460) + Math.floor(doe / 36524) - Math.floor(doe / 146096)) / 365);
  let y = yoe + era * 400;
  const doy = doe - (365 * yoe + Math.floor(yoe / 4) - Math.floor(yoe / 100));
  const mp = Math.floor((5 * doy + 2) / 153);
  const m = mp + (mp < 10 ? 3 : -9);
  y += m <= 2 ? 1 : 0;
  return y;
}
function parseDate(text) {
  const m = /^(-?\d+)-(\d{1,2})-(\d{1,2})$/.exec(String(text || '').trim());
  return m ? civilDays(Number(m[1]), Number(m[2]), Number(m[3])) : null;
}
const weekdayOf = days => (((days + 3) % 7) + 7) % 7;   /* 0 is Monday, as in the engine; 1970-01-01 was a Thursday */

class SimError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

function clampTo(v, x) { return Math.max(Math.min(x, v.hi), v.lo); }

/* "HH:MM" to seconds of the day, or null when it cannot be read. "24:00" is the end of the day. */
function clockSeconds(text) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(String(text));
  return m ? Number(m[1]) * 3600 + Number(m[2]) * 60 : null;
}

/* One plan: a list of regimens, read once, answering "what does each controlled input receive in this step window". */
class PlanSignal {
  constructor(regimens, stepSec, epochDay) {
    this.epochDay = epochDay;
    this.scheds = [];
    this.variables = [];
    for (const r of regimens || []) {
      if (!r || !r.variable) continue;
      const ev = this.event(r, stepSec);
      if (!ev) continue;
      this.scheds.push({ variable: r.variable, ev });
      if (!this.variables.includes(r.variable)) this.variables.push(r.variable);
    }
  }
  event(r, stepSec) {
    let ts = r.time_start, te = r.time_end;
    if (ts === undefined && te === undefined) { ts = '00:00'; te = '24:00'; }
    else if (ts === undefined) ts = '00:00';
    if (te === undefined) te = ts;
    const a = clockSeconds(ts), b = clockSeconds(te);
    if (a === null || b === null) return null;
    let win = null, at = null, nSteps = 1;
    if (ts !== te) {
      win = a >= b ? [[a, 86400], [0, b]] : [[a, b]];
      const daySec = b > a ? b - a : 86400 - a + b;
      nSteps = Math.max(1, Math.round(daySec / stepSec));
    } else at = a;
    const days = Array.isArray(r.days) && r.days.length ? new Set(r.days.map(d => DAY_NAMES[String(d).toLowerCase().slice(0, 3)]).filter(x => x !== undefined)) : null;
    const dr = Array.isArray(r.date_range) && r.date_range.length === 2 ? [parseDate(r.date_range[0]), parseDate(r.date_range[1])] : null;
    const value = Number(r.value === undefined ? 0 : r.value);
    return { days, dr, win, at, delta: r.delivery === 'level' ? value : value / nSteps };
  }
  /* The contributions of every controlled input in the window [prev, next) of the clock, in seconds. */
  at(prev, next) {
    const out = {};
    for (const v of this.variables) out[v] = [];
    const prevDay = Math.floor(prev / 86400), prevSec = prev - prevDay * 86400, nextSec = next % 86400;
    const crossed = Math.floor(next / 86400) > prevDay;
    const day = this.epochDay + prevDay, dow = weekdayOf(day);
    const ranges = crossed ? [[prevSec, 86400], [0, nextSec]] : [[prevSec, nextSec]];
    for (const { variable, ev } of this.scheds) {
      if (ev.days && !ev.days.has(dow)) continue;
      if (ev.dr) {
        if (ev.dr[0] !== null && day < ev.dr[0]) continue;
        if (ev.dr[1] !== null && day > ev.dr[1]) continue;
      }
      let fires;
      if (ev.win) fires = ranges.some(([a0, a1]) => ev.win.some(([b0, b1]) => a0 < b1 && b0 < a1));
      else if (crossed) fires = ev.at >= prevSec || ev.at < nextSec;
      else fires = prevSec <= ev.at && ev.at < nextSec;
      if (fires) out[variable].push(ev.delta);
    }
    return out;
  }
}

export class LMCore {
  /* config.model: model.json of a sim pack, the flat LM model. config.pack: its pack.json, which names the step, the inputs with how
     they are delivered and the outputs. */
  constructor(config) {
    const model = config && config.model, pack = config && config.pack;
    if (!model || !pack) throw new SimError('config', 'lm-sim requires the model and the pack.json of a sim pack');
    if (pack.kind !== 'sim') throw new SimError('config', `${pack.pack_id} is a ${pack.kind} pack, not a sim pack`);
    if (!pack.versions || pack.versions.contract !== CONTRACT_VERSION) throw new SimError('contract', `${pack.pack_id} needs sim contract ${pack.versions && pack.versions.contract}, this runtime speaks ${CONTRACT_VERSION}`);
    this.pack = pack;
    const sim = model.simulation || {};
    this.defaultLonlat = Array.isArray(sim.lonlat) && sim.lonlat.length >= 2 ? sim.lonlat.slice(0, 2).map(Number) : [NaN, NaN];
    const stepMinutes = Number(pack.step_minutes);
    if (!(stepMinutes > 0)) throw new SimError('config', 'pack.json requires step_minutes');
    this.stepMinutes = stepMinutes;
    this.stepSec = stepMinutes * 60;
    const unit = String(((sim.step_size || {}).unit) || 'minute').toLowerCase();
    this.timeUnitSec = UNIT_SEC[unit] || 60;
    this.startDay = parseDate(sim.start_date);
    this.vars = {};
    for (const [k, v] of Object.entries(model.variables || {})) {
      const d = v || {}, b = Array.isArray(d.bounds) ? d.bounds : [null, null];
      const value = Number(d.value === undefined ? 0 : d.value);
      if (!Number.isFinite(value)) throw new SimError('config', `variable ${k} has no numeric value (${d.value}); a distribution cannot run here`);
      this.vars[k] = { type: d.type || 'state', value, lo: b[0] === null || b[0] === undefined ? -Infinity : Number(b[0]), hi: b[1] === null || b[1] === undefined ? Infinity : Number(b[1]) };
    }
    this.eqs = Object.entries(model.equations || {}).map(([name, e], order) => {
      const u = String(e.step_unit || '').toLowerCase();
      const cond = typeof e.condition === 'string' ? compile(e.condition, `${name}.condition`) : null;
      const alwaysOff = e.condition === false || e.condition === 0;
      return { name, order, priority: Number(e.priority || 0), unitSec: UNIT_SEC[u] || null, cond, alwaysOff,
        dyn: Object.entries(e.dynamics || {}).map(([v, x]) => [v, compile(x, `${name}.${v}`)]) };
    }).sort((a, b) => b.priority - a.priority || a.order - b.order);
    const symbolNames = ['step', 'step_size', 'dt', 't', 'time'];
    this.symbols = symbolNames.filter(n => !(n in this.vars));
    this.inputs = pack.inputs || {};
    this.outputs = Object.keys(pack.outputs || {});
    for (const v of Object.keys(this.inputs)) {
      if (!this.vars[v] || this.vars[v].type !== 'input') throw new SimError('config', `pack.json names ${v} as an input, the model does not declare it as one`);
    }
    for (const v of this.outputs) if (!this.vars[v]) throw new SimError('config', `pack.json names ${v} as an output, the model does not declare it`);
    const plans = config.plans ? Object.entries(config.plans) : (sim.plans || []).map((p, i) => [p.id || `plan_${i}`, p.regimens || []]);
    this.planRegimens = new Map(plans);
    this.planIds = [...this.planRegimens.keys()];
    this.signals = new Map();
    this.subjects = new Map();
  }

  hello() {
    const p = this.pack;
    return {
      v: CONTRACT_VERSION, kind: 'hello', name: 'lm-sim', runtime_version: RUNTIME_VERSION, pack: p.pack_id, signature: p.signature,
      step_minutes: this.stepMinutes, inputs: this.inputs, outputs: p.outputs, plans: this.planIds, snapshot: true,
      tolerance: (p.parity && p.parity.relative) || EPSILON,
    };
  }

  signalFor(planId, epochDay) {
    const key = planId + '@' + epochDay;
    if (!this.signals.has(key)) this.signals.set(key, new PlanSignal(this.planRegimens.get(planId), this.stepSec, epochDay));
    return this.signals.get(key);
  }

  /* init: { v, kind: 'init', subjects: [{ id, plan, seed, overrides: { variable: value }, clock: { start_date, minute_of_day } }] }.
     overrides set initial values and parameters by name, the way a person file of the library does. */
  init(msg) {
    this.expect(msg, 'init');
    const warnings = [];
    this.subjects.clear();
    const ids = [];
    for (const s of msg.subjects || []) {
      if (s.id === undefined || s.id === null || this.subjects.has(String(s.id))) { warnings.push(`subject without a usable id or a repeated id: ${s.id}`); continue; }
      const id = String(s.id);
      this.subjects.set(id, this.fresh(id, s, warnings));
      ids.push(id);
    }
    return { v: CONTRACT_VERSION, kind: 'outputs', subjects: ids.map(id => this.report(this.subjects.get(id), [])), warnings };
  }

  /* add: one more subject without clearing the others, the same fields as a subject of init. */
  add(subject) {
    const warnings = [];
    const id = String(subject && subject.id);
    if (!subject || subject.id === undefined || subject.id === null) throw new SimError('subject', 'a subject needs an id');
    this.subjects.set(id, this.fresh(id, subject, warnings));
    return Object.assign(this.report(this.subjects.get(id), []), { warnings });
  }

  remove(id) { this.subjects.delete(String(id)); }

  fresh(id, s, warnings) {
    const values = {};
    for (const [k, v] of Object.entries(this.vars)) values[k] = v.value;
    Object.assign(values, TIME_CONSTANTS);
    for (const [k, x] of Object.entries(s.overrides || {})) {
      if (!(k in this.vars)) { warnings.push(`${id}: override of unknown variable ${k} dropped`); continue; }
      if (!Number.isFinite(Number(x))) { warnings.push(`${id}: override of ${k} is not a number, dropped`); continue; }
      values[k] = clampTo(this.vars[k], Number(x));
    }
    /* no plan field: the plan called default, if there is one. null: no plan at all. */
    let plan = s.plan === undefined ? (this.planIds.includes('default') ? 'default' : null) : s.plan === null ? null : String(s.plan);
    if (plan !== null && !this.planRegimens.has(plan)) { warnings.push(`${id}: unknown plan ${plan}, none is used`); plan = null; }
    const clock = s.clock || {};
    const startDay = clock.start_date ? parseDate(clock.start_date) : null;
    if (clock.start_date && startDay === null) warnings.push(`${id}: clock.start_date is not a date, the model's start date is used`);
    const lonlat = Array.isArray(s.lonlat) && s.lonlat.length >= 2 ? s.lonlat.slice(0, 2).map(Number) : this.defaultLonlat.slice();
    return { id, values, lonlat, time: 0, stepCount: 0, pendingMinutes: 0, pendingTotals: {}, plan, seed: s.seed === undefined ? null : s.seed,
      clockOffsetSec: Number(clock.minute_of_day || 0) * 60, epochDay: startDay !== null ? startDay : (this.startDay !== null ? this.startDay : civilDays(1900, 1, 1)), warned: new Set() };
  }

  expect(msg, kind) {
    if (!msg || msg.v !== CONTRACT_VERSION) throw new SimError('version', `the ${kind} message must carry v: ${CONTRACT_VERSION}`);
    if (msg.kind !== undefined && msg.kind !== kind) throw new SimError('kind', `expected a ${kind} message, got ${msg.kind}`);
  }

  /* step: { v, kind: 'step', minutes, subjects: [{ id, writes: [{ var, value, source }] }] } */
  step(msg) {
    this.expect(msg, 'step');
    const minutes = Number(msg.minutes);
    if (!(minutes >= 0) || !Number.isFinite(minutes)) throw new SimError('step', 'minutes must be a number of zero or more');
    const out = [], dropped = [];
    for (const entry of msg.subjects || []) {
      const sub = this.subjects.get(String(entry.id));
      if (!sub) { dropped.push(`unknown subject ${entry.id}`); continue; }
      const warnings = [];
      this.advance(sub, minutes, entry.writes || [], warnings);
      out.push(this.report(sub, warnings));
    }
    const r = { v: CONTRACT_VERSION, kind: 'outputs', subjects: out };
    if (dropped.length) r.warnings = dropped;
    return r;
  }

  /* Current outputs without moving time. */
  read(ids) {
    const subs = ids ? ids.map(id => this.subjects.get(String(id))).filter(Boolean) : [...this.subjects.values()];
    return { v: CONTRACT_VERSION, kind: 'outputs', subjects: subs.map(s => this.report(s, [])) };
  }

  /* The writes of one call as { level: {var: x}, total: {var: x} }. Several writes of a total add up; of a level, the source of highest
     priority wins (player, opt, event, plan), the last one among equals. */
  resolveWrites(writes, warnings) {
    const level = {}, total = {}, rank = {};
    for (const w of writes) {
      const v = w && w.var;
      const spec = this.inputs[v];
      if (!spec) { warnings.push(`${v} is not an input of this pack, the write is dropped`); continue; }
      const x = Number(w.value);
      if (!Number.isFinite(x)) { warnings.push(`the write to ${v} is not a number, dropped`); continue; }
      if (spec.delivery === 'level') {
        const r = SOURCES.indexOf(w.source); const k = r < 0 ? SOURCES.length : r;
        if (rank[v] === undefined || k <= rank[v]) { level[v] = x; rank[v] = k; }
      } else total[v] = (total[v] || 0) + x;
    }
    return { level, total };
  }

  advance(sub, minutes, writes, warnings) {
    const { level, total } = this.resolveWrites(writes, warnings);
    sub.pendingMinutes += minutes;
    const n = Math.floor(sub.pendingMinutes / this.stepMinutes + EPSILON);
    for (const [v, x] of Object.entries(total)) sub.pendingTotals[v] = (sub.pendingTotals[v] || 0) + x;
    if (n === 0) return;
    sub.pendingMinutes = Math.max(0, sub.pendingMinutes - n * this.stepMinutes);
    const perStep = {};
    for (const [v, x] of Object.entries(sub.pendingTotals)) perStep[v] = x / n;
    sub.pendingTotals = {};
    const signal = sub.plan === null ? null : this.signalFor(sub.plan, sub.epochDay);
    for (let k = 0; k < n; k++) {
      const prev = sub.clockOffsetSec + sub.time;
      if (signal) {
        const sig = signal.at(prev, prev + this.stepSec);
        for (const v of signal.variables) {
          if (v in level || !(v in this.vars)) continue;
          sub.values[v] = 0;
          for (const d of sig[v]) sub.values[v] = clampTo(this.vars[v], sub.values[v] + d);
        }
      }
      for (const [v, x] of Object.entries(level)) sub.values[v] = clampTo(this.vars[v], x);
      /* A total written by the game is added to what the plan gives in the same step, as two regimens on one input add in the engine. */
      for (const [v, x] of Object.entries(perStep)) {
        const fromPlan = signal && signal.variables.includes(v) ? sub.values[v] : 0;
        sub.values[v] = clampTo(this.vars[v], fromPlan + x);
      }
      this.substep(sub, warnings);
      /* An input the plan does not control falls back to its declared value after a step that received a total. */
      for (const v of Object.keys(perStep)) if (!(signal && signal.variables.includes(v))) sub.values[v] = this.vars[v].value;
    }
    /* A written level holds for the window of the call; afterwards the plan, or the declared value, serves again. */
    for (const v of Object.keys(level)) if (!(signal && signal.variables.includes(v))) sub.values[v] = this.vars[v].value;
  }

  substep(sub, warnings) {
    const env = sub.values, stepSec = this.stepSec;
    const t = sub.time / this.timeUnitSec, declared = stepSec / this.timeUnitSec;
    for (const s of this.symbols) env[s] = s === 't' || s === 'time' ? t : declared;
    env.year = civilYear(sub.epochDay + Math.floor((sub.clockOffsetSec + sub.time) / 86400));
    env.lonlat = sub.lonlat;
    const fail = (where, e) => {
      if (!sub.warned.has(where)) { sub.warned.add(where); warnings.push(`${where}: ${e.message}`); }
    };
    for (const eq of this.eqs) {
      if (eq.alwaysOff) continue;
      const eqStep = eq.unitSec ? stepSec / eq.unitSec : 1;
      for (const s of this.symbols) if (s !== 't' && s !== 'time') env[s] = eqStep;
      env.year = civilYear(sub.epochDay + Math.floor((sub.clockOffsetSec + sub.time) / 86400));
      env.lonlat = sub.lonlat;
      if (eq.cond) {
        let ok;
        try { ok = eq.cond.fn(env); } catch (err) { fail(eq.name + ' condition', err); continue; }
        if (!ok) continue;
      }
      for (const [v, e] of eq.dyn) {
        let x;
        try { x = e.fn(env); } catch (err) { fail(`${eq.name}.${v}`, err); continue; }
        if (!Number.isFinite(x)) continue;
        const spec = this.vars[v];
        env[v] = spec ? clampTo(spec, x) : x;
      }
    }
    sub.time += stepSec;
    sub.stepCount += 1;
  }

  report(sub, warnings) {
    const outputs = {};
    for (const v of this.outputs) outputs[v] = sub.values[v];
    return { id: sub.id, t: sub.time / 60, outputs, warnings };
  }

  /* Everything needed to continue a subject later, in a form that can be written as JSON. */
  snapshot(id) {
    const sub = this.subjects.get(String(id));
    if (!sub) throw new SimError('subject', `unknown subject ${id}`);
    const values = {};
    for (const k of Object.keys(this.vars)) values[k] = sub.values[k];
    return { v: CONTRACT_VERSION, kind: 'snapshot', runtime_version: RUNTIME_VERSION, pack: this.pack.pack_id, signature: this.pack.signature, subject: sub.id,
      state: { values, time: sub.time, step_count: sub.stepCount, pending_minutes: sub.pendingMinutes, pending_totals: { ...sub.pendingTotals },
        plan: sub.plan, seed: sub.seed, clock_offset_sec: sub.clockOffsetSec, epoch_day: sub.epochDay, lonlat: sub.lonlat } };
  }

  /* A snapshot restores into a core of the same signature: the same inputs and outputs, so a newer pack of the same body can continue it. */
  restore(snap) {
    this.expect(snap, 'snapshot');
    if (snap.signature !== this.pack.signature) throw new SimError('restore', `this snapshot was taken on ${snap.pack}, whose inputs and outputs differ`);
    const st = snap.state, values = {};
    Object.assign(values, TIME_CONSTANTS);
    for (const k of Object.keys(this.vars)) values[k] = k in st.values ? Number(st.values[k]) : this.vars[k].value;
    this.subjects.set(String(snap.subject), { id: String(snap.subject), values, time: st.time, stepCount: st.step_count, pendingMinutes: st.pending_minutes,
      pendingTotals: { ...st.pending_totals }, plan: st.plan, seed: st.seed, clockOffsetSec: st.clock_offset_sec, epochDay: st.epoch_day, lonlat: Array.isArray(st.lonlat) ? st.lonlat : this.defaultLonlat.slice(), warned: new Set() });
    return this.report(this.subjects.get(String(snap.subject)), []);
  }

  /* All variable values of a subject, for tests and tools. */
  variables(id) {
    const sub = this.subjects.get(String(id));
    const out = {};
    for (const k of Object.keys(this.vars)) out[k] = sub.values[k];
    return out;
  }
}

/* The init of a person of the pack: people.json of a sim pack holds, for every person file of the library compiled into it, the values
   that differ from the body and the seed. */
export function personSubject(people, name, id) {
  const p = people && people[name];
  if (!p) return null;
  return { id: id === undefined ? name : id, overrides: { ...(p.overrides || {}) }, seed: p.seed === undefined ? null : p.seed };
}

export { SimError };
