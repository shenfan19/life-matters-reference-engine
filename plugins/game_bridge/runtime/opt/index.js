/* The deciders of the opt contract. A game imports from here and nowhere else in this folder.
     import { makeOpt, forecastFromCore } from './lm_opt/index.js';
   See docs/README_opt_interface.md of the plugin this folder was copied from. */
export { makeOpt, forecastFromCore, RandomOpt, RolloutOpt, TableOpt, RuleOpt, OptError, OPT_CONTRACT_VERSION } from './opt.js';
export { OPT_RUNTIME_VERSION } from './version.js';
