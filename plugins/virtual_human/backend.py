"""The virtual human plugin: endpoints and a command line over one core (ADR 0185).

Two of the three shells of ADR 0185 are here, as siblings: the endpoints the GUI
calls, and `__main__` for agents, scripts and CI, the way `plugins/game_bridge`
already works. Neither wraps the other and neither wraps `cli/main.py`: both call
`vh_core` in this process. The third shell is the tests.

Every command is also an endpoint of the same name taking the same arguments
(ADR 0187 point 4), so anything done on the page can be reproduced by a command
and anything an agent runs can be opened on the page.

    python plugins/virtual_human/backend.py presets
    python plugins/virtual_human/backend.py run ref_male_35
    python plugins/virtual_human/backend.py runs
    python plugins/virtual_human/backend.py read <run_id>
    python plugins/virtual_human/backend.py judge <run_id>
    python plugins/virtual_human/backend.py diff <run_a> <run_b>
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from vh_core import diff as vh_diff            # noqa: E402
from vh_core import judge as vh_judge          # noqa: E402
from vh_core import judge_s as vh_judge_s      # noqa: E402
from vh_core import presets as vh_presets      # noqa: E402
from vh_core import runs as vh_runs            # noqa: E402
from vh_core import simulate as vh_sim         # noqa: E402
from vh_core import sweep as vh_sweep          # noqa: E402


class VirtualHuman:
    """The plugin. One method per command; the page calls them as endpoints."""

    def __init__(self, context=None):
        self.ctx = context

    def _log(self, msg):
        if self.ctx is not None and hasattr(self.ctx, 'log'):
            self.ctx.log(msg)

    # -- the six commands ---------------------------------------------------------

    def endpoint_presets(self, inputs=None):
        return {'presets': vh_presets.listing()}

    def endpoint_run(self, inputs):
        name = (inputs or {}).get('preset')
        if not name:
            raise ValueError('run needs a preset')
        self._log(f'virtual human: running preset {name}')
        r = vh_sim.run_preset(name, days=(inputs or {}).get('days'),
                              step_days=(inputs or {}).get('step_days'),
                              reuse=not (inputs or {}).get('force'))
        return {'run_id': r['run_id'], 'reused': r['reused'], 'dir': r['dir'],
                'identity': r['identity'], 'provenance': r['provenance']}

    def endpoint_runs(self, inputs=None):
        return {'runs': vh_runs.listing()}

    def endpoint_read(self, inputs):
        rid = (inputs or {}).get('run_id')
        if not rid:
            raise ValueError('read needs a run_id')
        out = vh_runs.read(rid)
        want = (inputs or {}).get('vars')
        if want:
            out['series'] = vh_runs.series(rid, vars_=want, plan=(inputs or {}).get('plan'))
        return out

    def endpoint_judge(self, inputs):
        rid = (inputs or {}).get('run_id')
        if not rid:
            raise ValueError('judge needs a run_id')
        r = vh_runs.read(rid)
        plan = (inputs or {}).get('plan', 'main')
        panel = (r.get('panel') or {}).get(plan) or {}
        ident = r.get('identity') or {}
        sex = (inputs or {}).get('sex') or 'male'
        # The cards written as a drift from the reference value need the empty run of
        # the same body, same days, same step — reused when it is already on disk.
        base = vh_sim.run_reference(ident.get('systems') or [], ident.get('days') or 365,
                                   ident.get('step_days') or 1.0, sex,
                                   ident.get('readout_day') or 90)
        baseline = (base.get('panel') or {}).get('main') or {}
        # The conservation checks are written over the whole window, not the end value.
        step = float(ident.get('step_days') or 1.0)
        series = vh_runs.series(rid, plan=plan)
        groups = {'P': vh_judge.judge_p(panel, sex, baseline=baseline,
                                        series=series, step_days=step)}
        verdict = {'run_id': rid, 'plan': plan, 'sex': sex, 'groups': groups,
                   'baseline_run': base['run_id'],
                   'engine_commit': ident.get('engine_commit'),
                   'models_commit': ident.get('models_commit')}
        verdict['requirements'] = vh_judge.requirement_lines(verdict)
        verdict['checks'] = [c for g in groups.values() for c in g['checks']]
        d = pathlib.Path(r['dir'])
        (d / 'verdict.json').write_text(json.dumps(verdict, ensure_ascii=False, indent=1), encoding='utf-8')
        md = verdict_markdown(verdict)
        (d / 'verdict.md').write_text(md, encoding='utf-8')
        kept = _keep_verdict(rid, verdict, md)
        if kept:
            verdict['kept_at'] = str(kept)
        return verdict

    def endpoint_sweep(self, inputs):
        """Sweep one input, or every input the S cards name, and judge it (R2)."""
        inputs = inputs or {}
        spec = {c['id']: c for c in vh_judge.load_spec('s')}
        which = inputs.get('cards') or sorted(spec)
        sex = inputs.get('sex') or 'male'
        days = int(inputs.get('days') or 365)
        step = float(inputs.get('step_days') or 1.0)
        per_side = int(inputs.get('per_side') or 4)
        done, skipped, sweeps = [], [], []
        for cid in which:
            card = spec.get(cid)
            if not card:
                skipped.append({'id': cid, 'why': 'no such card'})
                continue
            rng = card.get('range') or {}
            if rng.get('lo') is None or rng.get('hi') is None:
                skipped.append({'id': cid, 'why': 'the card states no range'})
                continue
            # The components that actually read this input, not the base body alone:
            # sweeping a disease or appetite input without its component shows nothing
            # moving, which would be read as a dead input.
            systems = vh_sweep.systems_for(card['input'])
            self._log(f"virtual human: sweeping {card.get('input')} for {cid}")
            try:
                run = vh_sweep.sweep(card['input'], rng['lo'], rng['hi'], systems,
                                     days=days, step_days=step, sex=sex, per_side=per_side,
                                     extra_inputs=(card.get('precondition_inputs') or None),
                                     label=f"sweep_{cid}_{card['input']}")
            except Exception as e:
                skipped.append({'id': cid, 'input': card.get('input'), 'why': str(e)})
                continue
            res = vh_judge_s.judge_card(card, run)
            res['systems'] = list(systems)
            if len(systems) > len(vh_sweep.assembly.BASE_SYSTEMS):
                res['notes'].append('judged with the optional component(s) '
                                    f"{', '.join(systems[len(vh_sweep.assembly.BASE_SYSTEMS):])} "
                                    'attached, because the base body does not read this input')
            done.append(res)
            sweeps.append(run)
        out = vh_judge_s.summarize(done, sweeps, list(spec.values()), n_expected=len(spec))
        out['skipped'] = skipped
        out['sex'] = sex
        # The S verdict is about a set of runs, so it lands like one: with an id of its
        # own, naming the sweeps it rests on. Otherwise it is the one result that
        # cannot be looked up again or compared with the next round's.
        ident = {'kind': 's_group', 'sex': sex, 'cards': [c['id'] for c in done],
                 'sweeps': [r['run_id'] for r in sweeps],
                 'days': days, 'step_days': step, 'per_side': per_side,
                 'engine_commit': (sweeps[0]['identity'].get('engine_commit') if sweeps else None),
                 'models_commit': (sweeps[0]['identity'].get('models_commit') if sweeps else None),
                 'vh_core': vh_runs.VH_CORE_VERSION}
        rid = vh_runs.run_id({**ident, 'preset': f's_group_{sex}'})
        d = vh_runs.runs_root() / rid
        d.mkdir(parents=True, exist_ok=True)
        (d / 'manifest.json').write_text(json.dumps(
            {'run_id': rid, 'identity': ident,
             'provenance': {'role': 'S group verdict over the sweeps it names'}},
            ensure_ascii=False, indent=1), encoding='utf-8')
        (d / 'verdict.json').write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                        encoding='utf-8')
        (d / 'verdict.md').write_text(_human(out) + '\n', encoding='utf-8')
        kept = _keep_verdict(rid, out, _human(out))
        out['verdict_id'] = rid
        out['dir'] = str(d)
        if kept:
            out['kept_at'] = str(kept)
        return out

    def endpoint_diff(self, inputs):
        a, b = (inputs or {}).get('a'), (inputs or {}).get('b')
        if not a or not b:
            raise ValueError('diff needs two run ids, a and b')
        return vh_diff.compare(a, b, plan=(inputs or {}).get('plan', 'main'),
                               at=(inputs or {}).get('at', 'panel'),
                               eps=float((inputs or {}).get('eps') or 0.0),
                               top=(inputs or {}).get('top'))


def _keep_verdict(rid: str, verdict: dict, md: str):
    """Copy a verdict where it survives the run directory (ADR 0187 point 7).

    The readout tables are large and disposable; a verdict is small and worth keeping,
    so a verdict of today can be compared with one of last month. The destination is
    the project's internal home, named by `VH_VERDICT_PATH`; with no such path set,
    nothing is copied and the run directory keeps the only copy.
    """
    root = os.environ.get('VH_VERDICT_PATH')
    if not root:
        return None
    d = pathlib.Path(root)
    try:
        d.mkdir(parents=True, exist_ok=True)
        (d / f'{rid}.json').write_text(json.dumps(verdict, ensure_ascii=False, indent=1), encoding='utf-8')
        (d / f'{rid}.md').write_text(md, encoding='utf-8')
        return d
    except OSError:
        return None


def verdict_markdown(v: dict) -> str:
    """The same verdict for a reader. Generated from the json, never written by hand."""
    L = [f"# Virtual human verdict — {v['run_id']}", '',
         f"Plan `{v['plan']}`, reference individual {v['sex']}. "
         f"Engine `{v.get('engine_commit')}`, model library `{v.get('models_commit')}`.", '',
         '| Requirement | Status | Passed | Failed | Marginal | Gaps | Judged |',
         '| --- | :-: | ---: | ---: | ---: | ---: | ---: |']
    for r in v.get('requirements', []):
        if r['status'] == 'not run':
            L.append(f"| {r['requirement']} {r['label']} | not run | | | | | |")
        else:
            L.append(f"| {r['requirement']} {r['label']} | {r['status']} | {r['passed']} | "
                     f"{r['failed']} | {r['marginal']} | {r['gap']} | {r['judged']} |")
    for name, g in (v.get('groups') or {}).items():
        bad = [c for c in g['checks'] if c['status'] in ('fail', 'marginal')]
        L += ['', f"## Group {name}: outside the expected interval ({len(bad)})", '']
        if not bad:
            L.append('None.')
            continue
        L += ['| id | readout | value | expected | over | in mdd | status |',
              '| --- | --- | ---: | --- | ---: | ---: | :-: |']
        for c in sorted(bad, key=lambda c: -(c.get('over_mdd') or 0.0)):
            om = c.get('over_mdd')
            carried = f" (interval carried over from {c['band_from']})" if c.get('band_from') else ''
            # A conservation check has no interval: what it has is the other side of
            # the equation it should agree with.
            if c.get('rhs') is not None:
                expected = f"= {c['rhs']:.6g} within {c.get('rel_tol', 0):.0%}"
                over = f"{c.get('rel_err', 0):.2%}"
            elif c.get('abs_max') is not None:
                expected = f"|.| <= {c['abs_max']:g}"
                over = f"{c.get('over', 0):.4g}"
            elif c.get('reference') is not None:
                expected = f"drift from {c['reference']:.6g} within {c.get('mdd', 0):.4g}"
                over = f"{c.get('over', 0):.4g}"
            else:
                expected = f"{c.get('lo')} to {c.get('hi')}"
                over = f"{c.get('over', 0):.4g}"
            L.append(f"| {c['id']} | `{c.get('var')}`{carried} | {c.get('value'):.6g} | "
                     f"{expected} | {over} | "
                     f"{('%.2f' % om) if om is not None else ''} | {c['status']} |")
        gaps = [c for c in g['checks'] if c['status'] == 'gap']
        if gaps:
            L += ['', f"Gaps, nothing to judge ({len(gaps)}): " +
                  ', '.join(f"{c['id']}" for c in gaps) + '.']
    return '\n'.join(L) + '\n'


# -- the command line shell --------------------------------------------------------

def _print(obj, raw: bool):
    if raw:
        print(json.dumps(obj, ensure_ascii=False, indent=1))
        return
    print(_human(obj))


def _human(o) -> str:
    if 'presets' in o:
        L = [f"{len(o['presets'])} preset(s):"]
        for p in o['presets']:
            if p.get('error'):
                L.append(f"  {p['id']:20s} broken: {p['error']}")
                continue
            ins = ', '.join(p['inputs_set']) if p['inputs_set'] else 'all inputs at the reference value'
            L.append(f"  {p['id']:20s} {p['systems']:>2d} systems, {p['sex']:6s} "
                     f"{p['days']:>4d} d step {p['step_days']}, panel day {p['readout_day']}; {ins}")
        return '\n'.join(L)
    if 'runs' in o:
        if not o['runs']:
            return 'no runs yet'
        L = [f"{len(o['runs'])} run(s):"]
        for r in o['runs']:
            L.append(f"  {r['run_id']:44s} {r['systems']:>2d} sys {str(r['days']):>4s} d  "
                     f"engine {r['engine_commit']} models {r['models_commit']}  "
                     f"{r['duration_s']}s  {'judged' if r['judged'] else '-'}")
        return '\n'.join(L)
    if o.get('group') == 'S':
        c, cells = o['counts'], o['cells']
        L = [f"S group, reference individual {o.get('sex')}: "
             f"{c['pass']} of {c['pass'] + c['fail'] + c['gap']} inputs pass "
             f"({c['fail']} fail, {c['gap']} cannot be judged)",
             f"  readout cells: {cells['pass']} pass, {cells['fail']} fail, "
             f"{cells['gap']} missing, {cells['no_bound']} with no stated bound"]
        if o['dead_inputs']:
            L.append(f"  dead inputs ({len(o['dead_inputs'])}): {', '.join(o['dead_inputs'])}")
        if o['reversals']:
            L.append(f"  direction reverses inside the range ({len(o['reversals'])}): "
                     f"{', '.join(o['reversals'])}")
        d = o['dead_readouts']
        if d.get('judged') is False:
            L.append(f"  dead readouts: {d.get('note')}")
        if d['n_dead']:
            L.append(f"  dead readouts ({d['n_dead']}, moved by fewer than "
                     f"{d['threshold']} inputs):")
            for x in d['dead']:
                z = x.get('inputs_that_leave_it_exactly_flat')
                flat = f", exactly flat under {z}" if z else ''
                L.append(f"    {x['var']:28s} moved by {x['inputs_that_move_it']} of "
                         f"{x.get('inputs_swept')} inputs{flat}")
        if o['uncoupled']:
            L.append(f"  coupling stated in prose, not applied ({len(o['uncoupled'])}): "
                     f"{', '.join(o['uncoupled'])}")
        if o.get('skipped'):
            L.append(f"  skipped ({len(o['skipped'])}):")
            for x in o['skipped']:
                L.append(f"    {x['id']} {x.get('input') or ''}: {x['why']}")
        bad = [(card, r) for card in o['checks'] for r in card['readouts']
               if r['status'] == 'fail']
        if bad:
            L.append(f"\n  failing cells ({len(bad)}):")
            for card, r in bad:
                why = r.get('why') or ''
                if r.get('reversals'):
                    seg = r['reversals'][0]
                    why += f" ({seg['from']:g} to {seg['to']:g}: {seg['delta']:+.4g})"
                L.append(f"    {card['id']}.{r['var']:24s} {card['input']:22s} "
                         f"want {r.get('direction_expected')}, saw {r.get('direction_seen')}, "
                         f"span {r.get('span', 0):.4g} vs bound {r.get('mdd')}  {why}")
        return '\n'.join(L)
    if 'requirements' in o:
        return verdict_markdown(o)
    if 'readouts' in o and 'identity' in o:
        i = o['identity']
        L = [f"diff {o['a']}", f"  -> {o['b']}", '']
        if not i['comparable']:
            L.append('NOT COMPARABLE, the runs differ structurally:')
            for k, (x, y) in i['structural'].items():
                L.append(f'  {k}: {x} -> {y}')
            L.append('')
        if i['components_changed']:
            L.append(f"components changed: {', '.join(i['components_changed'])}")
        if i['commits']:
            for k, (x, y) in i['commits'].items():
                L.append(f'  {k}: {x} -> {y}')
        if i['inputs_changed']:
            L.append('  inputs differ')
        L.append(f"\n{o['n_readouts_moved']} readout(s) moved at the {o['at']} day:")
        for r in o['readouts'][:40]:
            if r.get('only_in'):
                L.append(f"  {r['var']:28s} only in run {r['only_in']}")
                continue
            rel = f"{r['rel']:+.3%}" if r['rel'] is not None else '  n/a '
            L.append(f"  {r['var']:28s} {r['a']:>12.5g} -> {r['b']:>12.5g}  {r['delta']:>+12.5g}  {rel}")
        vd = o['verdict']
        if not vd.get('judged'):
            L.append(f"\nverdict: {vd.get('note')}")
        else:
            L.append(f"\nverdict: {len(vd['newly_pass'])} newly pass, {len(vd['newly_fail'])} newly fail, "
                     f"{vd['unchanged']} unchanged")
            for c in vd['newly_fail']:
                L.append(f"  newly FAIL {c['id']} {c.get('readout')} = {c.get('value')}")
            for c in vd['newly_pass']:
                L.append(f"  newly pass {c['id']} {c.get('readout')} = {c.get('value')}")
        return '\n'.join(L)
    if 'run_id' in o and 'provenance' in o and 'panel' not in o:
        p, i = o['provenance'], o['identity']
        return (f"run {o['run_id']}{' (reused)' if o.get('reused') else ''}\n"
                f"  {len(i['systems'])} systems, {i['days']} d, step {i['step_days']}, "
                f"panel day {i['readout_day']}\n"
                f"  engine {i['engine_commit']}, models {i['models_commit']}, vh_core {i['vh_core']}\n"
                f"  plans {p.get('plans')}, {p.get('n_states')} states, {p.get('duration_s')}s\n"
                f"  {o['dir']}")
    return json.dumps(o, ensure_ascii=False, indent=1)


def main(argv=None):
    # `--json` is accepted before or after the command: argparse would otherwise force
    # it in front, and typing it after the command is the natural thing to do.
    argv = list(sys.argv[1:] if argv is None else argv)
    as_json = '--json' in argv
    argv = [a for a in argv if a != '--json']

    ap = argparse.ArgumentParser(prog='virtual_human', description=__doc__.split('\n')[0])
    ap.add_argument('--json', action='store_true', help='print the raw json an endpoint returns')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('presets', help='the presets this engine has')
    p = sub.add_parser('run', help='run a preset and write the run')
    p.add_argument('preset')
    p.add_argument('--days', type=int)
    p.add_argument('--step-days', type=float, dest='step_days')
    p.add_argument('--force', action='store_true', help='run again even if the run id exists')
    sub.add_parser('runs', help='the runs on this machine')
    p = sub.add_parser('read', help='the manifest, panel and verdict of a run')
    p.add_argument('run_id')
    p.add_argument('--vars', nargs='*')
    p.add_argument('--plan', default=None)
    p = sub.add_parser('judge', help='judge a run against the expectations of the library')
    p.add_argument('run_id')
    p.add_argument('--plan', default='main')
    p.add_argument('--sex', default='male')
    p = sub.add_parser('sweep', help='sweep the inputs of the S cards and judge them (R2)')
    p.add_argument('cards', nargs='*', help='card ids, e.g. S01 S05; default every card')
    p.add_argument('--sex', default='male')
    p.add_argument('--days', type=int, default=365)
    p.add_argument('--step-days', type=float, dest='step_days', default=1.0)
    p.add_argument('--per-side', type=int, dest='per_side', default=4,
                   help='amplitudes between the reference value and each end')
    p = sub.add_parser('diff', help='compare two runs, in numbers and in judgement')
    p.add_argument('a')
    p.add_argument('b')
    p.add_argument('--plan', default='main')
    p.add_argument('--at', default='panel', choices=['start', 'panel', 'end', 'drift'])
    p.add_argument('--eps', type=float, default=0.0)
    p.add_argument('--top', type=int)
    a = ap.parse_args(argv)
    a.json = as_json

    vh = VirtualHuman()
    try:
        if a.cmd == 'presets':
            out = vh.endpoint_presets()
        elif a.cmd == 'run':
            out = vh.endpoint_run({'preset': a.preset, 'days': a.days,
                                   'step_days': a.step_days, 'force': a.force})
        elif a.cmd == 'runs':
            out = vh.endpoint_runs()
        elif a.cmd == 'read':
            out = vh.endpoint_read({'run_id': a.run_id, 'vars': a.vars, 'plan': a.plan})
        elif a.cmd == 'sweep':
            out = vh.endpoint_sweep({'cards': a.cards, 'sex': a.sex, 'days': a.days,
                                     'step_days': a.step_days, 'per_side': a.per_side})
        elif a.cmd == 'judge':
            out = vh.endpoint_judge({'run_id': a.run_id, 'plan': a.plan, 'sex': a.sex})
        else:
            out = vh.endpoint_diff({'a': a.a, 'b': a.b, 'plan': a.plan, 'at': a.at,
                                    'eps': a.eps, 'top': a.top})
    except Exception as e:
        print(f'Failed: {e}', file=sys.stderr)
        return 1
    _print(out, a.json)
    return 0


if __name__ == '__main__':
    sys.exit(main())
