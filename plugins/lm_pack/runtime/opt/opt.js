/* lm-opt: the deciders of the opt contract, version 2 (README_lm_pack.md of the plugin, section 4). A decider answers one question,
   what to do next. It reads a decide message and returns a choices message; it never changes a body. Bodies belong to the cores of the
   sim contract, and the adapter of the game merges what a decider chose with the other writes before a core steps.

   A candidate is a list of writes to inputs of the sim pack, the same writes a game sends in a step. The objectives and constraints of a
   rollout decider are those of the optimization block of the LM file the opt pack was made from, so a choice made in a game and an
   optimization run in the engine judge by the same rule.

   Kinds:
     rule      a function the host supplies, with parameters from opt.json
     weighted  a candidate drawn by weight, from the seed of the message
     rollout   every candidate tried over the horizon through the forecast port of the adapter, the best feasible one taken
     table     a candidate read off a table keyed by bins of the outputs, the table made offline

   No decider draws from Math.random: the same message with the same seed gives the same choices. */
import { OPT_CONTRACT_VERSION } from './version.js';

const KINDS = ['rule', 'weighted', 'rollout', 'table'];
const METRICS = ['final', 'max', 'min', 'mean'];

export class OptError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

function checkMessage(msg) {
  if (!msg || msg.v !== OPT_CONTRACT_VERSION) throw new OptError('version', `a message of opt contract ${msg && msg.v} is refused, this runtime speaks ${OPT_CONTRACT_VERSION}`);
  if (msg.kind !== 'decide') throw new OptError('kind', `a decider reads decide messages, not ${msg.kind}`);
}

/* A small string hash and a seeded generator, so a draw depends on the seed, the time and the subject and nothing else. */
function hash(text) {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 16777619) >>> 0; }
  return h >>> 0;
}
function uniform(seed) {
  let t = (seed + 0x6D2B79F5) >>> 0;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

function pick(c) { return c ? { choice: c.id, writes: c.writes || [], actions: c.actions || [] } : { choice: null, writes: [], actions: [] }; }

/* Candidates of a subject: the ones the adapter offers, or else the grid of the decisions of opt.json, every combination of values. */
function candidatesOf(subject, spec) {
  if (Array.isArray(subject.candidates) && subject.candidates.length) return subject.candidates;
  let list = [{ id: '', writes: [] }];
  for (const d of spec.decisions || []) {
    const next = [];
    for (const c of list) for (const x of d.values || []) next.push({ id: (c.id ? c.id + ',' : '') + `${d.variable}=${x}`, writes: c.writes.concat([{ var: d.variable, value: x, source: 'opt' }]) });
    list = next;
  }
  return list.length === 1 && !list[0].id ? [] : list;
}

/* "<= 1.2" to a test of a number. */
function conditionTest(text) {
  const m = /^\s*(<=|>=|==|<|>)\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*$/.exec(String(text));
  if (!m) throw new OptError('spec', `a constraint condition must be a comparison with a number, not ${text}`);
  const y = Number(m[2]);
  return { '<=': x => x <= y, '>=': x => x >= y, '==': x => x === y, '<': x => x < y, '>': x => x > y }[m[1]];
}

function metricOf(values, metric) {
  if (!values.length) return NaN;
  if (metric === 'max') return Math.max(...values);
  if (metric === 'min') return Math.min(...values);
  if (metric === 'mean') return values.reduce((a, b) => a + b, 0) / values.length;
  return values[values.length - 1];
}

/* scoreSeries(series, objectives, constraints) judges a forecast the way the optimizer of the engine judges a run: every objective is a
   metric of an output over the horizon; a constraint without a metric must hold at every step. Returns { feasible, f }, f in the order of
   the objectives, each signed so that smaller is better. */
export function scoreSeries(series, objectives, constraints) {
  const col = v => series.map(o => o[v]).filter(x => typeof x === 'number');
  let feasible = true;
  for (const c of constraints || []) {
    const test = conditionTest(c.condition), xs = col(c.variable);
    if (c.metric ? !test(metricOf(xs, c.metric)) : !xs.every(test)) { feasible = false; break; }
  }
  const f = (objectives || []).map(o => {
    const x = metricOf(col(o.variable), o.metric || 'final');
    return o.direction === 'maximize' ? -x : x;
  });
  return { feasible, f };
}

/* Lexicographic comparison of two signed objective vectors: the first objective decides, the next breaks a tie. */
function better(a, b) {
  for (let i = 0; i < a.length; i++) {
    if (Math.abs(a[i] - b[i]) > 1e-12 * (1 + Math.abs(b[i]))) return a[i] < b[i];
  }
  return false;
}

class Decider {
  constructor(spec) {
    this.spec = spec || {};
    this.name = this.spec.name || this.spec.kind;
  }
  hello() {
    return { v: OPT_CONTRACT_VERSION, kind: 'hello', name: this.name, opt_kind: this.spec.kind, for_sim: this.spec.for_sim || null,
      reads: (this.spec.objectives || []).map(o => o.variable).concat((this.spec.constraints || []).map(c => c.variable)),
      writes: (this.spec.decisions || []).map(d => d.variable), needs_forecast: false, deterministic: true, snapshot: false };
  }
  decide(msg) {
    checkMessage(msg);
    const warnings = [];
    const subjects = (msg.subjects || []).map(s => Object.assign({ id: s.id }, this.one(s, msg, warnings)));
    return { v: OPT_CONTRACT_VERSION, kind: 'choices', subjects, warnings };
  }
}

export class WeightedOpt extends Decider {
  one(subject, msg) {
    const list = candidatesOf(subject, this.spec);
    if (!list.length) return pick(null);
    const weights = list.map(c => (typeof c.weight === 'number' && c.weight >= 0 ? c.weight : 1));
    const total = weights.reduce((a, b) => a + b, 0);
    if (total <= 0) return pick(null);
    let u = uniform(hash(`${msg.seed || 0}|${msg.t || 0}|${subject.id}`)) * total;
    const scores = Object.fromEntries(list.map((c, j) => [c.id, weights[j] / total]));
    for (let i = 0; i < list.length; i++) { u -= weights[i]; if (u < 0) return Object.assign(pick(list[i]), { scores }); }
    return Object.assign(pick(list[list.length - 1]), { scores });
  }
}

export class RolloutOpt extends Decider {
  constructor(spec, forecast) {
    super(spec);
    if (typeof forecast !== 'function') throw new OptError('port', 'a rollout decider requires the forecast port of the adapter');
    for (const o of spec.objectives || []) if (o.metric && !METRICS.includes(o.metric)) throw new OptError('spec', `unknown metric ${o.metric}`);
    if (!(spec.objectives || []).length) throw new OptError('spec', 'a rollout decider needs at least one objective');
    this.forecast = forecast;
  }
  hello() { return Object.assign(super.hello(), { needs_forecast: true }); }
  one(subject, msg, warnings) {
    const cap = this.spec.max_evaluations || Infinity, list = candidatesOf(subject, this.spec);
    if (list.length > cap) warnings.push(`subject ${subject.id}: ${list.length} candidates, only the first ${cap} were tried`);
    let best = null, bestF = null;
    const scores = {};
    for (const c of list.slice(0, cap)) {
      const series = this.forecast(subject.id, c.writes || [], this.spec.horizon_minutes) || [];
      const s = scoreSeries(series, this.spec.objectives, this.spec.constraints);
      scores[c.id] = s.feasible ? s.f : null;
      if (s.feasible && (bestF === null || better(s.f, bestF))) { best = c; bestF = s.f; }
    }
    return Object.assign(pick(best), { scores });
  }
}

export class TableOpt extends Decider {
  key(outputs) {
    return (this.spec.bins || []).map(([v, edges]) => {
      const x = outputs[v];
      let i = 0;
      while (i < edges.length && typeof x === 'number' && x >= edges[i]) i++;
      return i;
    }).join(',');
  }
  one(subject) {
    const id = (this.spec.table || {})[this.key(subject.outputs || {})];
    const want = id === undefined ? this.spec.default : id;
    return pick(candidatesOf(subject, this.spec).find(c => c.id === want) || null);
  }
}

/* A rule is a function the host supplies: rule(msg, params) returns { subjects?, world? } in the shape of a choices message. The decide
   message may carry a world, a whole picture the rule reads at once, when the choice divides something among subjects. */
export class RuleOpt extends Decider {
  constructor(spec, rule) {
    super(spec);
    if (typeof rule !== 'function') throw new OptError('rule', `the rule "${spec && spec.rule}" was not supplied by the host`);
    this.rule = rule;
  }
  decide(msg) {
    checkMessage(msg);
    const out = this.rule(msg, this.spec.params || {}) || {};
    return { v: OPT_CONTRACT_VERSION, kind: 'choices', subjects: out.subjects || [], world: out.world, warnings: out.warnings || [] };
  }
}

/* forecastFromCore(core) makes the forecast port from an lm-sim core: it gives the writes of a candidate in the first step of the core,
   steps the subject through the horizon one step at a time, collects the outputs of every step, and puts the subject back as it was. */
export function forecastFromCore(core) {
  return (id, writes, minutes) => {
    const snap = core.snapshot(id), step = core.stepMinutes, v = core.hello().v, series = [];
    try {
      let done = 0;
      while (done < minutes) {
        const m = Math.min(step, minutes - done);
        const r = core.step({ v, kind: 'step', minutes: m, subjects: [{ id, writes: done === 0 ? writes : [] }] });
        series.push((r.subjects[0] || {}).outputs || {});
        done += m;
      }
      return series;
    } finally { core.restore(snap); }
  };
}

/* makeOpt(spec, ports) builds a decider from opt.json. ports.rules maps rule names to functions, ports.forecast is the forecast port. */
export function makeOpt(spec, ports = {}) {
  if (!spec || !KINDS.includes(spec.kind)) throw new OptError('kind', `unknown opt kind "${spec && spec.kind}", one of ${KINDS.join(', ')}`);
  if (spec.kind === 'weighted') return new WeightedOpt(spec);
  if (spec.kind === 'table') return new TableOpt(spec);
  if (spec.kind === 'rollout') return new RolloutOpt(spec, ports.forecast);
  return new RuleOpt(spec, (ports.rules || {})[spec.rule]);
}
