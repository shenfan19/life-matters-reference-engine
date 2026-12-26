"""Does the virtual human pass right now, and may the three answers be read together?

One place, one answer, which ADR 0187 says the question has never had. This lives in
the core rather than in the plugin shell because both shells ask it: the page shows it
at the top and the command line prints it, and a second copy of this reasoning would
be a second answer.

The honest answer has two parts, and the second is the one worth having. Three
different commands judge the three requirements and land three different artifacts,
so a P verdict from before a component changed and an S verdict from after it are each
true of the body they were run against and must not be added up. The run manifests
carry the engine and library commits exactly so that this can be checked instead of
assumed. The same goes for coverage: a verdict over two of the S group's twenty-nine
inputs is a debugging run, not the state of the body.
"""
from __future__ import annotations

import datetime as _dt
import json

from . import runs

#: How many cards a whole verdict of each group covers.
WHOLE = {'S': 29, 'D': 9}


def current(sex: str = 'male') -> dict:
    """Does the virtual human pass right now, and may the three answers be read together?

    One place, one answer, which ADR 0187 says the question has never had. The three
    requirements are judged by three different commands landing three different
    artifacts, so the honest answer has two parts: what each of them says, and
    whether they were said about the same body. A P verdict from before a component
    changed and an S verdict from after it are each true and must not be added up;
    the run manifests carry the engine and library commits exactly so that this can
    be checked instead of assumed.
    """
    want = {'s_group': 'S', 'd_group': 'D', 'run': 'P'}
    latest: dict = {}
    for row in runs.listing():
        rid = row['run_id']
        d = runs.runs_root() / rid
        f = d / 'verdict.json'
        group = want.get(row['kind'])
        if group is None or not f.is_file():
            continue
        try:
            v = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        # The individual is on the verdict, not on the run manifest: a preset names
        # it and the identity hash carries the preset, so reading the manifest for
        # it had matched the female run against a request for the male one.
        if (v.get('sex') or 'male') != sex:
            continue
        # A verdict of the first runs carries no timestamp, so the file's own time
        # stands in. Without it the newest verdict was not the one picked and the
        # page would have shown a two-card debugging sweep as the current state.
        when = row.get('started_at') or _dt.datetime.fromtimestamp(
            f.stat().st_mtime).astimezone().isoformat(timespec='seconds')
        if group in latest and latest[group]['when'] >= when:
            continue
        latest[group] = {'verdict_id': rid, 'when': when, 'verdict': v, 'row': row}

    groups, commits = {}, {}
    for group in ('P', 'S', 'D'):
        got = latest.get(group)
        if not got:
            groups[group] = {'status': 'not run'}
            continue
        v, row = got['verdict'], got['row']
        counts = ((v.get('groups') or {}).get('P') or {}).get('counts') if group == 'P' \
            else v.get('counts')
        counts = counts or {}
        judged = counts.get('pass', 0) + counts.get('fail', 0) + counts.get('marginal', 0)
        # How much of the group this verdict actually covers. A verdict over two of
        # the S group's twenty-nine inputs is a debugging run, not the state of the
        # body, and the one number at the top must not be read off it in silence.
        n_covered, n_whole = {
            'P': (judged + counts.get('gap', 0), None),
            'S': (len(v.get('checks') or []), 29),
            'D': (len(v.get('cards') or []), 9)}[group]
        partial = bool(n_whole and n_covered < n_whole)
        groups[group] = {
            'status': ('pass' if counts.get('fail', 0) == 0 and judged else
                       'fail' if counts.get('fail', 0) else 'not judged'),
            'counts': counts, 'judged': judged, 'verdict_id': got['verdict_id'],
            'when': got['when'], 'engine_commit': row.get('engine_commit'),
            'models_commit': row.get('models_commit'),
            'covers': n_covered, 'of': n_whole, 'partial': partial,
            'partial_note': (f'this verdict covers {n_covered} of the {n_whole} cards of the '
                             'group, so it is a partial run and not the state of the body'
                             if partial else None),
            'cards_failing': ((v.get('tiers') or {}).get('counted') or {}).get('cards_failing')
            if group == 'D' else None,
            'dead_inputs': v.get('dead_inputs') if group == 'S' else None,
        }
        commits[group] = (row.get('engine_commit'), row.get('models_commit'))

    pairs = set(commits.values())
    coherent = len(pairs) <= 1
    return {'sex': sex, 'groups': groups,
            'requirements': [
                {'requirement': 'R1', 'group': 'P',
                 'label': 'resting physiology and perturbation discipline',
                 **groups['P']},
                {'requirement': 'R2', 'group': 'S',
                 'label': 'robustness and clear change', **groups['S']},
                {'requirement': 'R3', 'group': 'D',
                 'label': 'medically recognisable change under illness', **groups['D']}],
            'coherent': coherent,
            'commits': {g: {'engine': c[0], 'models': c[1]} for g, c in commits.items()},
            'why_not_coherent': (None if coherent else
                                 'the three verdicts were not made against the same body: '
                                 + '; '.join(f'{g} on engine {c[0]} models {c[1]}'
                                             for g, c in sorted(commits.items()))
                                 + '. Each is true of the body it was run against and they '
                                   'cannot be added up. Rerun the older ones.'),
            'runs_root': str(runs.runs_root())}
