// Runs a sim pack on lm-sim, and an opt pack on lm-opt, and prints what they gave as JSON on one line. The checks of lm_pack.py use it,
// so what a check sees is what a game computes. The subject follows the first plan of the file, the one the engine runs.
//   node pack_check.mjs sim <sim pack folder> <minutes> [<person>]
//       Output: { minutes, step_minutes, series: [{ minute, outputs }], variables, types, warnings }
//   node pack_check.mjs opt <sim pack folder> <opt pack folder> <minute to decide at> [<person>]
//       Steps the subject to the minute, asks the decider over the grid of its decisions, prints the choices message.
import fs from 'node:fs';
import path from 'node:path';
import { LMCore, personSubject } from '../runtime/sim/index.js';
import { makeOpt, forecastFromCore } from '../runtime/opt/index.js';

const [mode, ...args] = process.argv.slice(2);
const read = (dir, f) => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
const readIf = (dir, f) => (fs.existsSync(path.join(dir, f)) ? read(dir, f) : {});

function start(dir, person) {
  const pack = read(dir, 'pack.json'), model = read(dir, 'model.json'), people = readIf(dir, 'people.json');
  const core = new LMCore({ model, pack });
  const subject = person ? personSubject(people, person, 'subject') : { id: 'subject' };
  if (!subject) throw new Error(`the pack has no person ${person}`);
  /* the first plan of the file, the one the engine runs, so that the two can be compared */
  subject.plan = (pack.plans || []).length ? pack.plans[0] : null;
  const init = core.init({ v: 2, kind: 'init', subjects: [subject] });
  const warnings = [...(init.warnings || []), ...((init.subjects[0] || {}).warnings || [])];
  return { core, init, warnings };
}

function run(core, minutes, warnings, series) {
  const step = core.stepMinutes;
  let done = 0;
  while (done < minutes) {
    const m = Math.min(step, minutes - done);
    const r = core.step({ v: 2, kind: 'step', minutes: m, subjects: [{ id: 'subject', writes: [] }] });
    done += m;
    const s = r.subjects[0] || {};
    for (const w of s.warnings || []) if (!warnings.includes(w)) warnings.push(w);
    if (series) series.push({ minute: done, outputs: s.outputs || {} });
  }
}

if (mode === 'sim') {
  const [dir, total, person] = args;
  const { core, init, warnings } = start(dir, person);
  const series = [{ minute: 0, outputs: (init.subjects[0] || {}).outputs || {} }];
  run(core, Number(total), warnings, series);
  const types = Object.fromEntries(Object.entries(core.vars).map(([k, v]) => [k, v.type]));
  console.log(JSON.stringify({ minutes: Number(total), step_minutes: core.stepMinutes, series, variables: core.variables('subject'), types, warnings }));
} else if (mode === 'opt') {
  const [simDir, optDir, at, person] = args;
  const { core, warnings } = start(simDir, person);
  run(core, Number(at), warnings, null);
  const spec = read(optDir, 'opt.json');
  const decider = makeOpt(spec, { forecast: forecastFromCore(core) });
  const before = JSON.stringify(core.variables('subject'));
  const outputs = core.read(['subject']).subjects[0].outputs;
  const choices = decider.decide({ v: 2, kind: 'decide', t: Number(at), seed: 0, subjects: [{ id: 'subject', outputs }] });
  choices.body_unchanged = JSON.stringify(core.variables('subject')) === before;
  choices.sim_warnings = warnings;
  console.log(JSON.stringify(choices));
} else {
  console.error('usage: node pack_check.mjs sim <pack> <minutes> [<person>] | opt <sim pack> <opt pack> <minute> [<person>]');
  process.exit(2);
}
