// Runs a sim pack on the LM core of runtime/sim and prints what it gave, as JSON on one line. The export checks and the trial run of the
// export page use it, so what the page shows is what a game will compute.
//   node plugins/game_bridge/tools/pack_check.mjs <pack folder> <minutes> [<minutes per call>] [<handles as JSON>]
// The subject starts from the default preset of the pack, if it has one. handles is a list of writes repeated in every call.
// Output: { minutes, step_minutes, series: [{ minute, readouts }], variables, types, warnings }
import fs from 'node:fs';
import path from 'node:path';
import { LMCore } from '../runtime/sim/lm_core.js';

const [dir, total, per, writes] = process.argv.slice(2);
const read = f => JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
const pack = read('pack.json'), model = read('model.json'), bridge = read('bridge.json');
const core = new LMCore({ model, bridge });
const id = 'subject';
const hello = core.hello();
const warnings = [];
const init = core.init({ v: 1, kind: 'init', vocabulary_version: pack.versions.vocabulary, subjects: [{ id, preset: hello.presets.includes('default') ? 'default' : null }] });
warnings.push(...(init.warnings || []), ...((init.subjects[0] || {}).warnings || []));
const minutes = Number(total), call = Number(per || hello.step_minutes), handles = writes ? JSON.parse(writes) : [];
const series = [{ minute: 0, readouts: (init.subjects[0] || {}).readouts || {} }];
let done = 0;
while (done < minutes) {
  const m = Math.min(call, minutes - done);
  const r = core.step({ v: 1, kind: 'step', minutes: m, subjects: [{ id, handles }] });
  done += m;
  const s = r.subjects[0] || {};
  for (const w of s.warnings || []) if (!warnings.includes(w)) warnings.push(w);
  series.push({ minute: done, readouts: s.readouts || {} });
}
const types = Object.fromEntries(Object.entries(core.vars).map(([k, v]) => [k, v.type]));
console.log(JSON.stringify({ minutes, step_minutes: hello.step_minutes, series, variables: core.variables(id), types, warnings }));
