// Conformance of lm-sim and lm-opt to the contracts of README_lm_pack.md, on a small model written here.
//   node plugins/lm_pack/tests/conformance.mjs
import { LMCore, personSubject } from '../runtime/sim/index.js';
import { makeOpt, forecastFromCore, scoreSeries } from '../runtime/opt/index.js';

let failed = 0;
const check = (name, ok, detail) => { console.log((ok ? 'pass ' : 'FAIL ') + name + (detail === undefined ? '' : '  ' + detail)); if (!ok) failed++; };
const throws = f => { try { f(); return false; } catch { return true; } };

const model = {
  variables: {
    k: { type: 'parameter', value: 0.1 }, inflow: { type: 'input', value: 0 }, lamp: { type: 'input', value: 0 },
    level: { type: 'state', value: 10, bounds: [0, 100] }, shown: { type: 'state', value: 0 },
  },
  equations: {
    fill: { priority: 10, step_unit: 'hour', dynamics: { level: 'level + inflow - step * k * level' } },
    show: { priority: -10, dynamics: { shown: 'level / 100 + lamp' } },
  },
  simulation: { start_date: '2026-01-01', step_size: { value: 10, unit: 'minute' }, output_variables: ['shown', 'level'],
    plans: [{ id: 'default', regimens: [{ variable: 'inflow', time_start: '08:00', time_end: '09:00', value: 6 }, { variable: 'lamp', value: 0, delivery: 'level' }] }] },
};
const pack = { pack_id: 'tank@1', kind: 'sim', step_minutes: 10, signature: 'abc', versions: { contract: 2 },
  inputs: { inflow: { delivery: 'total' }, lamp: { delivery: 'level' } }, outputs: { shown: {}, level: {} } };
const make = () => new LMCore({ model, pack });

{
  const c = make();
  check('a message of another contract is refused', throws(() => c.init({ v: 1, kind: 'init', subjects: [] })));
  check('a pack of another contract is refused', throws(() => new LMCore({ model, pack: { ...pack, versions: { contract: 1 } } })));
  check('a pack naming an input the model does not have as one is refused', throws(() => new LMCore({ model, pack: { ...pack, inputs: { level: { delivery: 'total' } } } })));
  const r = c.init({ v: 2, kind: 'init', subjects: [{ id: 'a' }, { id: 'a' }] });
  check('init answers outputs by variable name, a repeated id is warned', r.subjects.length === 1 && 'level' in r.subjects[0].outputs && r.warnings.length === 1);
  const s = c.step({ v: 2, kind: 'step', minutes: 10, subjects: [{ id: 'a', writes: [{ var: 'inflow', value: 4 }, { var: 'inflow', value: 1 }, { var: 'level', value: 99 }] }] });
  const x = s.subjects[0];
  check('totals written in one call add up, a write to a non-input is dropped with a warning', Math.abs(x.outputs.level - (10 + 5 - (10 / 60) * 0.1 * 10)) < 1e-12 && x.warnings.length === 1, JSON.stringify(x));
  check('outputs carry the time in minutes', x.t === 10);
  const before = c.variables('a').level;
  c.step({ v: 2, kind: 'step', minutes: 4, subjects: [{ id: 'a', writes: [{ var: 'inflow', value: 3 }] }] });
  check('a call shorter than a step keeps its total for the next step', c.variables('a').level === before);
  c.step({ v: 2, kind: 'step', minutes: 6, subjects: [{ id: 'a', writes: [] }] });
  check('the kept total is put in at the next step that runs', c.variables('a').level > before);
  c.step({ v: 2, kind: 'step', minutes: 10, subjects: [{ id: 'a', writes: [{ var: 'lamp', value: 1, source: 'plan' }, { var: 'lamp', value: 2, source: 'player' }, { var: 'lamp', value: 3, source: 'event' }] }] });
  check('of several levels the source of highest priority wins', Math.abs(c.variables('a').shown - (c.variables('a').level / 100 + 2)) < 1e-12);
  const snap = JSON.parse(JSON.stringify(c.snapshot('a')));
  const after = c.step({ v: 2, kind: 'step', minutes: 600, subjects: [{ id: 'a', writes: [] }] }).subjects[0].outputs;
  c.restore(snap);
  const again = c.step({ v: 2, kind: 'step', minutes: 600, subjects: [{ id: 'a', writes: [] }] }).subjects[0].outputs;
  check('a snapshot written as JSON restores the same future', JSON.stringify(after) === JSON.stringify(again));
  check('a snapshot of another signature is refused', throws(() => new LMCore({ model, pack: { ...pack, signature: 'other' } }).restore(snap)));
}
{
  const c = make();
  const sub = personSubject({ ada: { overrides: { k: 0.2 }, seed: 7 } }, 'ada', 'p1');
  c.init({ v: 2, kind: 'init', subjects: [sub, { id: 'p2' }] });
  check('a person of people.json starts with its own values', c.variables('p1').k === 0.2 && c.variables('p2').k === 0.1 && personSubject({}, 'ada') === null);
  c.add({ id: 'p3' }); c.remove('p2');
  check('subjects can be added and removed', c.subjects.has('p3') && !c.subjects.has('p2') && c.subjects.has('p1'));
}
{
  const c = make();
  c.init({ v: 2, kind: 'init', subjects: [{ id: 'a', clock: { minute_of_day: 480 } }] });
  const port = forecastFromCore(c), before = JSON.stringify(c.variables('a'));
  const series = port('a', [{ var: 'inflow', value: 5 }], 60);
  check('the forecast port gives one output per step and leaves the body as it was', series.length === 6 && JSON.stringify(c.variables('a')) === before);
  const spec = { kind: 'rollout', objectives: [{ variable: 'level', metric: 'mean', direction: 'minimize' }], horizon_minutes: 120,
    decisions: [{ variable: 'inflow', values: [0, 5, 10] }] };
  const d = makeOpt(spec, { forecast: port });
  const r = d.decide({ v: 2, kind: 'decide', t: 0, subjects: [{ id: 'a', outputs: {} }] });
  check('a rollout decider tries the grid and keeps the best', r.subjects[0].choice === 'inflow=0' && Object.keys(r.subjects[0].scores).length === 3, JSON.stringify(r.subjects[0].scores));
  const max = makeOpt({ ...spec, objectives: [{ variable: 'level', metric: 'final', direction: 'maximize' }] }, { forecast: port }).decide({ v: 2, kind: 'decide', subjects: [{ id: 'a', outputs: {} }] });
  check('maximize turns the order', max.subjects[0].choice === 'inflow=10');
  const cons = makeOpt({ ...spec, constraints: [{ variable: 'level', condition: '>= 20', metric: 'final' }] }, { forecast: port }).decide({ v: 2, kind: 'decide', subjects: [{ id: 'a', outputs: {} }] });
  check('an infeasible candidate is never chosen', cons.subjects[0].choice !== 'inflow=0' && cons.subjects[0].scores['inflow=0'] === null, JSON.stringify(cons.subjects[0].scores));
  const offered = d.decide({ v: 2, kind: 'decide', subjects: [{ id: 'a', outputs: {}, candidates: [{ id: 'x', writes: [{ var: 'inflow', value: 9 }] }, { id: 'y', writes: [] }] }] });
  check('candidates the adapter offers take the place of the grid', offered.subjects[0].choice === 'y');
  check('a decide message of another contract is refused', throws(() => d.decide({ v: 1, kind: 'decide', subjects: [] })));
  const s = scoreSeries([{ level: 1 }, { level: 3 }], [{ variable: 'level', metric: 'max', direction: 'minimize' }], [{ variable: 'level', condition: '< 2' }]);
  check('a constraint without a metric must hold at every step', s.feasible === false && s.f[0] === 3);
}
{
  const w = makeOpt({ kind: 'weighted' });
  const msg = { v: 2, kind: 'decide', t: 5, seed: 3, subjects: [{ id: 'a', candidates: [{ id: 'p', weight: 1 }, { id: 'q', weight: 3 }] }] };
  check('a weighted decider repeats itself for the same message', JSON.stringify(w.decide(msg)) === JSON.stringify(w.decide(msg)));
  const t = makeOpt({ kind: 'table', bins: [['level', [5, 15]]], table: { 0: 'low', 1: 'mid' }, default: 'high' });
  const pick = level => t.decide({ v: 2, kind: 'decide', subjects: [{ id: 'a', outputs: { level }, candidates: [{ id: 'low' }, { id: 'mid' }, { id: 'high' }] }] }).subjects[0].choice;
  check('a table decider reads its bins', pick(1) === 'low' && pick(10) === 'mid' && pick(20) === 'high');
  const rule = makeOpt({ kind: 'rule', rule: 'r', params: { a: 1 } }, { rules: { r: (m, p) => ({ world: { got: p.a, t: m.t } }) } });
  check('a rule decider passes the world through', rule.decide({ v: 2, kind: 'decide', t: 9 }).world.got === 1);
}
{
  const placeTimeModel = {
    variables: { admitted: { type: 'state', value: 0 } },
    equations: { gate: { condition: 'in_box(lonlat, [[97, 123], [18, 42]]) and 960 <= year <= 1279', dynamics: { admitted: '1' } } },
    simulation: { start_date: '1070-01-01', lonlat: [120.2, 30.25], step_size: { value: 1, unit: 'day' }, output_variables: ['admitted'] },
  };
  const placeTimePack = { ...pack, pack_id: 'place-time@1', step_minutes: 1440, inputs: {}, outputs: { admitted: {} } };
  const c = new LMCore({ model: placeTimeModel, pack: placeTimePack });
  c.init({ v: 2, kind: 'init', subjects: [{ id: 'in_region' }, { id: 'out_region', lonlat: [0, 0] }] });
  const r = c.step({ v: 2, kind: 'step', minutes: 1440, subjects: [{ id: 'in_region' }, { id: 'out_region' }] });
  check('LM 1.1 year and lonlat context runs an in_box condition', r.subjects[0].outputs.admitted === 1 && r.subjects[1].outputs.admitted === 0, JSON.stringify(r.subjects.map(x => x.outputs)));
}
console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
