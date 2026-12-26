"""Judging a sweep against the S cards (ADR 0186, requirement R2).

The criteria are the expectation file's own, not this module's invention:

  change        at least one main readout moves by more than its clinically
                distinguishable bound, in the direction the literature gives, and
                monotonically across the range
  dead input    every main readout moves by no more than its bound. A one-way input
                — a nutrient that saturates — is judged on its effective side only
  banded        where a card states a band, the direction is judged inside it, and
                outside it only what the card asks for, such as not falling below
                the reference value
  segmented     the range is cut into segments and the direction is judged in each;
                a segment going the wrong way by more than the bound is a reversal
                even when both ends of the full range are right
  finite        no non-finite value anywhere in the sweep
  dead readout  judged across cards, not within one: a readout that fewer than six
                inputs can move past its bound is dead, and so is the system it
                belongs to

A sweep says nothing about a readout the body holds fixed for another reason, so the
verdict distinguishes 'did not move' from 'could not be judged'.
"""
from __future__ import annotations

import math

import numpy as _np

from . import sweep as _sweep

SEGMENTS = 4
DEAD_READOUT_MIN_INPUTS = 6


def _finite(vals) -> bool:
    return all(v is not None and math.isfinite(v) for v in vals)


def _direction_of(xs, ys) -> str:
    """Which way a readout goes as the input rises: up, down or flat."""
    if len(ys) < 2:
        return 'flat'
    d = float(ys[-1] - ys[0])
    return 'up' if d > 0 else ('down' if d < 0 else 'flat')


def _monotone(ys, tol: float) -> bool:
    """Monotone within a tolerance: a wobble under the bound is not a turn."""
    a = _np.asarray(ys, dtype=float)
    if a.size < 3:
        return True
    d = _np.diff(a)
    return bool((d >= -tol).all() or (d <= tol).all())


def _segments(xs, ys, n: int = SEGMENTS):
    """Split a sweep into n segments of the input range, each as (x0, x1, dy)."""
    a, b = _np.asarray(xs, dtype=float), _np.asarray(ys, dtype=float)
    if a.size < n + 1:
        n = max(1, a.size - 1)
    edges = _np.linspace(a[0], a[-1], n + 1)
    out = []
    for k in range(n):
        m = (a >= edges[k]) & (a <= edges[k + 1])
        if m.sum() < 2:
            continue
        out.append((float(edges[k]), float(edges[k + 1]), float(b[m][-1] - b[m][0])))
    return out


def judge_card(card: dict, run: dict, at: str = 'panel') -> dict:
    """One S card against one sweep of its input."""
    cid, var_in = card.get('id'), card.get('input')
    sw = (run.get('identity') or {}).get('sweep') or {}
    rows = _sweep.ordered(run, at)
    one_way = bool(card.get('one_way')) or var_in in ('vitamin_c_mg', 'iodine_ug', 'thiamine_mg')

    out = {'id': cid, 'group': 'S', 'input': var_in, 'run_id': run.get('run_id'),
           'reference': sw.get('reference'), 'range': sw.get('range'),
           'one_way': one_way, 'readouts': [], 'notes': []}

    if card.get('coupled_with'):
        # A card that needs two inputs moved together states how in prose, which this
        # cannot read. The sweep moved one input only, so say so rather than pass.
        out['notes'].append('coupling stated in prose and not applied: the other inputs '
                            'stayed at their reference values, so a cell whose mechanism '
                            'needs the coupling is not judged by this run')
        out['coupling_applied'] = False

    moved_any, any_judged = False, False
    for spec in (card.get('readouts') or []):
        v = spec.get('var')
        mdd = spec.get('mdd')
        r = {'var': v, 'direction_expected': spec.get('direction'), 'mdd': mdd}
        pairs = rows.get(v)
        if not pairs:
            r['status'] = 'gap'
            r['note'] = 'the run has no such readout'
            out['readouts'].append(r)
            continue
        xs = [p[0] for p in pairs]
        ys = [p[1] for p in pairs]
        if not _finite(ys):
            r.update(status='fail', note='the sweep produced a non-finite value')
            out['readouts'].append(r)
            continue
        lo_v, hi_v = min(ys), max(ys)
        change = hi_v - lo_v
        r.update(span=change, at_low=ys[0], at_high=ys[-1],
                 direction_seen=_direction_of(xs, ys))
        if mdd is None:
            # The expectation file states no bound for this readout, so whether it
            # moved enough is not a question this card can answer.
            r['status'] = 'no_bound'
            r['note'] = 'the expectations give no distinguishable bound for this readout'
            out['readouts'].append(r)
            continue
        any_judged = True
        mdd = float(mdd)
        over = change > mdd
        moved_any = moved_any or over

        band = spec.get('band')
        if band:
            m = [(x, y) for x, y in pairs if float(band['lo']) <= x <= float(band['hi'])]
            r['band'] = [float(band['lo']), float(band['hi'])]
            if len(m) >= 2:
                r['direction_in_band'] = _direction_of([p[0] for p in m], [p[1] for p in m])
                r['span_in_band'] = max(p[1] for p in m) - min(p[1] for p in m)
            dir_ok = r.get('direction_in_band') == spec.get('direction')
            outside = spec.get('outside_band')
            if outside == 'not_below_reference':
                ref_y = ys[xs.index(min(xs, key=lambda x: abs(x - (sw.get('reference') or 0.0))))]
                worst = min(y for x, y in pairs if x > float(band['hi'])) if any(
                    x > float(band['hi']) for x in xs) else ref_y
                r['outside_band'] = {'rule': outside, 'reference': ref_y, 'worst': worst,
                                     'ok': worst >= ref_y - mdd}
                dir_ok = dir_ok and r['outside_band']['ok']
            r['status'] = 'pass' if (dir_ok and r.get('span_in_band', 0) > mdd) else 'fail'
        else:
            dir_ok = r['direction_seen'] == spec.get('direction')
            r['monotone'] = _monotone(ys, mdd)
            r['status'] = 'pass' if (over and dir_ok and r['monotone']) else 'fail'
            if not over:
                r['why'] = 'the change does not reach the distinguishable bound'
            elif not dir_ok:
                r['why'] = 'the direction is opposite to the literature'
            elif not r['monotone']:
                r['why'] = 'not monotone across the range'

        # Segmented direction: a reversal in any band of amplitude counts, even when
        # both ends of the full range are right.
        segs, reversals = _segments(xs, ys), []
        want = spec.get('direction')
        for x0, x1, dy in segs:
            seen = 'up' if dy > 0 else ('down' if dy < 0 else 'flat')
            if want and seen not in ('flat', want) and abs(dy) > mdd:
                reversals.append({'from': x0, 'to': x1, 'delta': dy})
        if reversals:
            r['reversals'] = reversals
            r['status'] = 'fail'
            r['why'] = 'the direction reverses inside the range'
        out['readouts'].append(r)

    if card.get('known_defect'):
        out['known_defect'] = card['known_defect']
    if card.get('dead_zone'):
        out['dead_zone'] = card['dead_zone']

    passed = [r for r in out['readouts'] if r['status'] == 'pass']
    out['dead_input'] = bool(any_judged and not moved_any and not one_way)
    out['status'] = 'pass' if passed and not out['dead_input'] else 'fail'
    if not any_judged:
        out['status'] = 'gap'
        out['notes'].append('no readout of this card has a distinguishable bound')
    out['counts'] = {
        'pass': len(passed),
        'fail': len([r for r in out['readouts'] if r['status'] == 'fail']),
        'gap': len([r for r in out['readouts'] if r['status'] == 'gap']),
        'no_bound': len([r for r in out['readouts'] if r['status'] == 'no_bound']),
    }
    return out


def bounds_by_readout(spec: list) -> dict:
    """The distinguishable bound of every readout the S cards name."""
    out: dict = {}
    for card in spec:
        for r in (card.get('readouts') or []):
            v, m = r.get('var'), r.get('mdd')
            if v and m is not None:
                out.setdefault(v, float(m))
    return out


def dead_readouts(sweeps: list, bounds: dict, n_expected: int | None = None) -> dict:
    """Which readouts almost no input moves — the converse of a dead input.

    Read by readout rather than by input: a readout fewer than six of the inputs can
    move past its bound says its system is not wired in, which no per-input criterion
    can ask. Every input is counted, not only the cards that name the readout, because
    the question is how the readout answers the whole input layer.
    """
    moved: dict = {v: 0 for v in bounds}
    flat: dict = {v: 0 for v in bounds}
    n_inputs = 0
    for run in sweeps:
        rows = _sweep.ordered(run)
        if not rows:
            continue
        n_inputs += 1
        for v, bound in bounds.items():
            pairs = rows.get(v)
            if not pairs:
                continue
            ys = [p[1] for p in pairs if p[1] is not None]
            if not ys:
                continue
            span = max(ys) - min(ys)
            if span > bound:
                moved[v] += 1
            elif span == 0.0:
                flat[v] += 1
    # The criterion counts how many of the inputs move a readout, so it means nothing
    # when only a few were swept: every readout would look dead. Below that, say so.
    if n_expected and n_inputs < n_expected:
        return {'dead': [], 'n_dead': 0, 'n_readouts': len(bounds), 'inputs_swept': n_inputs,
                'threshold': DEAD_READOUT_MIN_INPUTS, 'judged': False,
                'note': f'not judged: {n_inputs} of {n_expected} inputs were swept, and this '
                        f'criterion counts inputs, so a partial sweep would call every '
                        f'readout dead'}
    out = []
    for v in sorted(bounds):
        if moved[v] < DEAD_READOUT_MIN_INPUTS:
            out.append({'var': v, 'inputs_that_move_it': moved[v], 'inputs_swept': n_inputs,
                        'inputs_that_leave_it_exactly_flat': flat[v], 'bound': bounds[v],
                        'threshold': DEAD_READOUT_MIN_INPUTS})
    return {'dead': out, 'n_dead': len(out), 'n_readouts': len(bounds),
            'inputs_swept': n_inputs, 'threshold': DEAD_READOUT_MIN_INPUTS, 'judged': True}


def summarize(cards: list, sweeps: list | None = None, spec: list | None = None,
              n_expected: int | None = None) -> dict:
    counts = {'pass': 0, 'fail': 0, 'gap': 0}
    for c in cards:
        counts[c['status'] if c['status'] in counts else 'gap'] += 1
    cells = {'pass': 0, 'fail': 0, 'gap': 0, 'no_bound': 0}
    for c in cards:
        for k, v in c['counts'].items():
            cells[k] += v
    dead_in = [c['id'] for c in cards if c.get('dead_input')]
    reversed_cells = [f"{c['id']}.{r['var']}" for c in cards for r in c.get('readouts', [])
                      if r.get('reversals')]
    return {'group': 'S', 'counts': counts, 'cells': cells,
            'dead_inputs': dead_in, 'reversals': reversed_cells,
            'dead_readouts': (dead_readouts(sweeps, bounds_by_readout(spec), n_expected)
                              if sweeps and spec else
                              {'dead': [], 'n_dead': 0, 'judged': False,
                               'note': 'needs every sweep to judge'}),
            'uncoupled': [c['id'] for c in cards if c.get('coupling_applied') is False],
            'checks': cards}
