// The deciders of runtime/opt against the opt contract.
//   node plugins/game_bridge/tests/conformance/run_opt.mjs
// A random decider gives the same choice for the same seed, time and subject, and follows the weights over many draws; a table decider
// reads the bins; a rollout decider tries each candidate through the forecast port of a real core and takes the cheapest feasible one,
// and leaves the core as it was; a rule decider hands the world of the message to the rule; wrong messages are refused.
import { makeOpt, forecastFromCore, OptError } from '../../runtime/opt/index.js';
import { LMCore } from '../../runtime/sim/lm_core.js';
import { model, bridge } from './toy_system.mjs';

let failed = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'pass' : 'FAIL'} ${name}${detail ? '  ' + detail : ''}`); if (!ok) failed++; };
const msg = (subjects, extra = {}) => Object.assign({ v: 1, kind: 'decide', t: 0, seed: 1, subjects }, extra);

// random
const r = makeOpt({ kind: 'random' });
const m1 = msg([{ id: 'a', candidates: [{ id: 'x', weight: 1 }, { id: 'y', weight: 3 }] }], { seed: 9, t: 30 });
check('random: the same message gives the same choice', JSON.stringify(r.decide(m1)) === JSON.stringify(r.decide(m1)));
let ys = 0;
for (let t = 0; t < 4000; t++) if (r.decide(Object.assign({}, m1, { t })).subjects[0].choice === 'y') ys++;
check('random: the draws follow the weights', Math.abs(ys / 4000 - 0.75) < 0.03, (ys / 4000).toFixed(3));
check('random: no candidate gives no choice', r.decide(msg([{ id: 'a' }])).subjects[0].choice === null);

// table
const tb = makeOpt({ kind: 'table', bins: [['fatigue', [0.3, 0.6]]], table: { 0: 'work', 1: 'slow', 2: 'rest' }, default: 'rest' });
const pickAt = f => tb.decide(msg([{ id: 'a', readouts: { fatigue: f }, candidates: [{ id: 'work' }, { id: 'slow' }, { id: 'rest' }] }])).subjects[0].choice;
check('table: the bins choose', pickAt(0.1) === 'work' && pickAt(0.45) === 'slow' && pickAt(0.9) === 'rest', [pickAt(0.1), pickAt(0.45), pickAt(0.9)].join(','));

// rollout on a real core
const core = new LMCore({ model, bridge });
core.init({ v: 1, kind: 'init', subjects: [{ id: 'p' }] });
const before = JSON.stringify(core.snapshot('p'));
const ro = makeOpt({ kind: 'rollout', objective: { hydration_deficit: 1 }, constraints: { fatigue: { max: 0.9 } }, horizon_minutes: 240, max_evaluations: 8 }, { forecast: forecastFromCore(core) });
const water = [0, 0.5, 2].map(x => ({ id: 'drink_' + x, handles: [{ concept: 'fluid_intake', mode: 'total', value: x, source: 'dispatch' }] }));
const out = ro.decide(msg([{ id: 'p', candidates: water }])).subjects[0];
check('rollout: the most water leaves the lowest hydration deficit', out.choice === 'drink_2', JSON.stringify(out.scores));
check('rollout: the core is back where it was', JSON.stringify(core.snapshot('p')) === before);
check('rollout: hello asks for the forecast port', ro.hello().needs_forecast === true);
let refused = '';
try { makeOpt({ kind: 'rollout', objective: {}, horizon_minutes: 60, max_evaluations: 2 }); } catch (e) { refused = e.code; }
check('rollout: without the forecast port it is refused', refused === 'port');

// rule
const rule = makeOpt({ kind: 'rule', rule: 'split', params: { k: 2 } }, { rules: { split: (m, p) => ({ world: { got: m.world.n * p.k } }) } });
check('rule: the world goes to the rule and back', rule.decide(msg([], { world: { n: 21 } })).world.got === 42);

// refusals
let code = '';
try { r.decide({ v: 2, kind: 'decide', subjects: [] }); } catch (e) { code = e instanceof OptError ? e.code : 'other'; }
check('a message of another contract version is refused', code === 'version');
code = '';
try { makeOpt({ kind: 'oracle' }); } catch (e) { code = e.code; }
check('an unknown kind is refused', code === 'kind');

console.log(failed ? `${failed} failed` : 'all passed');
process.exit(failed ? 1 : 0);
