/* lm-opt, the runtime that runs opt packs. A game imports from here and nowhere else in this folder:
     import { makeOpt, forecastFromCore } from './lm/runtime/opt/index.js';
   The contract is in README_lm_pack.md of the lm_pack plugin of the LM Reference Engine, which this folder was copied from. */
export { makeOpt, forecastFromCore, scoreSeries, OptError } from './opt.js';
export { OPT_RUNTIME_VERSION, OPT_CONTRACT_VERSION } from './version.js';
