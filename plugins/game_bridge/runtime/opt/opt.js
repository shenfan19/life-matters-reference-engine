/* The deciders of the opt contract. A decider answers one question: what to do next. It reads a decide message and returns a
   choices message; it never changes a body. Bodies belong to the cores of the sim contract, and the adapter in the middle merges
   what a decider chose with every other source of writes before a core steps. See docs/README_opt_interface.md of the plugin.

   Kinds:
     rule     a pure function the host supplies, with parameters from opt.json
     random   a candidate drawn by weight, from the seed of the message
     rollout  every candidate tried over a horizon through the forecast port the adapter gives, the cheapest feasible one taken
     table    a candidate read off a table keyed by the bins of the readouts, the table made offline

   No decider draws from Math.random: the same message with the same seed gives the same choices. */

export const OPT_CONTRACT_VERSION = 1;
const KINDS = ['rule', 'random', 'rollout', 'table'];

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
  let a = seed >>> 0;
  a = (a + 0x6D2B79F5) >>> 0;
  let t = a;
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

function candidatesOf(subject) { return Array.isArray(subject.candidates) ? subject.candidates : []; }
function pick(c) { return c ? { choice: c.id, handles: c.handles || [], actions: c.actions || [] } : { choice: null, handles: [], actions: [] }; }

class Decider {
  constructor(spec) {
    this.spec = spec || {};
    this.name = this.spec.name || this.spec.kind;
  }
  hello() {
    return { v: OPT_CONTRACT_VERSION, kind: 'hello', name: this.name, opt_kind: this.spec.kind,
      reads: { concepts: this.spec.reads || [], features: this.spec.features || [] },
      writes: { handles: this.spec.handles || {}, actions: this.spec.actions || [] },
      needs_forecast: false, deterministic: true, snapshot: false };
  }
  decide(msg) {
    checkMessage(msg);
    const warnings = [];
    const subjects = (msg.subjects || []).map(s => Object.assign({ id: s.id }, this.one(s, msg, warnings)));
    return { v: OPT_CONTRACT_VERSION, kind: 'choices', subjects, warnings };
  }
}

export class RandomOpt extends Decider {
  one(subject, msg) {
    const list = candidatesOf(subject);
    if (!list.length) return pick(null);
    const weights = list.map(c => (typeof c.weight === 'number' && c.weight > 0 ? c.weight : (c.weight === 0 ? 0 : 1)));
    const total = weights.reduce((a, b) => a + b, 0);
    if (total <= 0) return pick(null);
    let u = uniform(hash(`${msg.seed || 0}|${msg.t || 0}|${subject.id}`)) * total;
    for (let i = 0; i < list.length; i++) { u -= weights[i]; if (u < 0) return Object.assign(pick(list[i]), { scores: Object.fromEntries(list.map((c, j) => [c.id, weights[j] / total])) }); }
    return pick(list[list.length - 1]);
  }
}

/* cost of the readouts at the end of the horizon: the weighted sum of the objective, or Infinity when a constraint is broken */
function costOf(readouts, objective, constraints) {
  for (const [c, lim] of Object.entries(constraints || {})) {
    const x = readouts[c];
    if (typeof x !== 'number') continue;
    if (lim.max !== undefined && x > lim.max) return Infinity;
    if (lim.min !== undefined && x < lim.min) return Infinity;
  }
  let cost = 0;
  for (const [c, w] of Object.entries(objective || {})) cost += w * (typeof readouts[c] === 'number' ? readouts[c] : 0);
  return cost;
}

export class RolloutOpt extends Decider {
  constructor(spec, forecast) {
    super(spec);
    if (typeof forecast !== 'function') throw new OptError('port', 'a rollout decider requires the forecast port of the adapter');
    this.forecast = forecast;
  }
  hello() { return Object.assign(super.hello(), { needs_forecast: true }); }
  one(subject, msg, warnings) {
    const cap = this.spec.max_evaluations || Infinity, list = candidatesOf(subject);
    if (list.length > cap) warnings.push(`subject ${subject.id}: ${list.length} candidates, only the first ${cap} were tried`);
    let best = null, bestCost = Infinity;
    const scores = {};
    for (const c of list.slice(0, cap)) {
      const r = this.forecast(subject.id, c.handles || [], this.spec.horizon_minutes);
      const cost = costOf(r || {}, this.spec.objective, this.spec.constraints);
      scores[c.id] = cost;
      if (cost < bestCost) { best = c; bestCost = cost; }
    }
    return Object.assign(pick(best), { scores });
  }
}

export class TableOpt extends Decider {
  key(readouts) {
    return (this.spec.bins || []).map(([c, edges]) => {
      const x = readouts[c];
      let i = 0;
      while (i < edges.length && typeof x === 'number' && x >= edges[i]) i++;
      return i;
    }).join(',');
  }
  one(subject) {
    const id = (this.spec.table || {})[this.key(subject.readouts || {})];
    const want = id === undefined ? this.spec.default : id;
    return pick(candidatesOf(subject).find(c => c.id === want) || null);
  }
}

/* A rule is a function the host supplies: rule(msg, params) returns { subjects?, world? } in the shape of a choices message.
   The decide message may carry a world, a whole snapshot that the rule reads at once, when the choice is an allocation among
   subjects rather than one choice per subject; the choices then carry a world too. */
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

/* forecastFromCore(core) makes the forecast port from any core of the sim contract that can snapshot: it steps a copy of the subject
   through the horizon with the given handles, reads the readouts, and puts the subject back. */
export function forecastFromCore(core) {
  return (id, handles, minutes) => {
    const snap = core.snapshot(id);
    try {
      const r = core.step({ v: 1, kind: 'step', minutes, subjects: [{ id, handles }] });
      return (r.subjects[0] || {}).readouts || {};
    } finally { core.restore(snap); }
  };
}

/* makeOpt(spec, ports) builds a decider from the content of opt.json. ports.rules maps rule names to functions, ports.forecast is the
   forecast port. */
export function makeOpt(spec, ports = {}) {
  if (!spec || !KINDS.includes(spec.kind)) throw new OptError('kind', `unknown opt kind "${spec && spec.kind}", one of ${KINDS.join(', ')}`);
  if (spec.kind === 'random') return new RandomOpt(spec);
  if (spec.kind === 'table') return new TableOpt(spec);
  if (spec.kind === 'rollout') return new RolloutOpt(spec, ports.forecast);
  return new RuleOpt(spec, (ports.rules || {})[spec.rule]);
}
