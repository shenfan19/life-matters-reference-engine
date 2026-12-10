/* lm-sim, the runtime that runs sim packs. A game imports from here and nowhere else in this folder:
     import { LMCore, personSubject } from './lm/runtime/sim/index.js';
   The contract is in README_lm_pack.md of the lm_pack plugin of the LM Reference Engine, which this folder was copied from. */
export { LMCore, SimError, personSubject } from './lm_core.js';
export { compile } from './expr.js';
export { RUNTIME_VERSION, CONTRACT_VERSION } from './version.js';
