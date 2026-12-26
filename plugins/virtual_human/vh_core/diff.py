"""Comparing two runs (ADR 0187 point 4).

Two things are reported, and the second is the one that answers whether an
iteration made progress: how the numbers moved, and how the judgement moved —
what newly passes, what newly fails, what is unchanged.

A difference in the numbers means nothing until the manifests agree about what
was being compared, so the manifests are diffed first and the answer always
carries that part. This is what the first acceptance round lacked when two roles
reached opposite conclusions about the same readout.
"""
from __future__ import annotations

from . import runs

# Fields of the identity that make two runs incomparable rather than merely different.
_STRUCTURAL = ('systems', 'days', 'step_days', 'readout_day', 'people')


def identity_diff(a: dict, b: dict) -> dict:
    """What the two runs differ in before any number is compared."""
    ia, ib = a.get('identity', {}), b.get('identity', {})
    out: dict = {'preset': [ia.get('preset'), ib.get('preset')] if ia.get('preset') != ib.get('preset') else None,
                 'structural': {}, 'components_changed': [], 'inputs_changed': False, 'commits': {}}
    for k in _STRUCTURAL:
        if ia.get(k) != ib.get(k):
            out['structural'][k] = [ia.get(k), ib.get(k)]
    ca, cb = ia.get('components') or {}, ib.get('components') or {}
    out['components_changed'] = sorted(k for k in set(ca) | set(cb) if ca.get(k) != cb.get(k))
    out['inputs_changed'] = (ia.get('plans') != ib.get('plans'))
    for k in ('engine_commit', 'models_commit', 'vh_core'):
        if ia.get(k) != ib.get(k):
            out['commits'][k] = [ia.get(k), ib.get(k)]
    out['comparable'] = not out['structural']
    return out


def panel_diff(a: dict, b: dict, plan: str = 'main', at: str = 'panel', eps: float = 0.0) -> list:
    """Readout by readout, the move from run a to run b at the panel day."""
    pa = (a.get('panel') or {}).get(plan) or {}
    pb = (b.get('panel') or {}).get(plan) or {}
    rows = []
    for v in sorted(set(pa) | set(pb)):
        x, y = pa.get(v, {}).get(at), pb.get(v, {}).get(at)
        if x is None or y is None:
            rows.append({'var': v, 'a': x, 'b': y, 'delta': None, 'rel': None, 'only_in': 'a' if y is None else 'b'})
            continue
        d = y - x
        if abs(d) <= eps:
            continue
        # A relative move against a baseline that sits at zero says nothing — a
        # readout whose reference value is 0.0008 shows 46000% and is not the row
        # to read first. Those are reported with the relative figure left out.
        rel = (d / x) if (x not in (0, None) and abs(x) > 1e-6) else None
        if rel is not None and abs(rel) > 10.0:
            rel = None                      # the baseline sits at zero: a ratio says nothing
        rows.append({'var': v, 'a': x, 'b': y, 'delta': d, 'rel': rel})
    rows.sort(key=lambda r: (r['rel'] is None, -abs(r['rel'] or 0.0), -abs(r['delta'] or 0.0)))
    return rows


def verdict_diff(a: dict, b: dict) -> dict:
    """What newly passes, what newly fails, what is unchanged."""
    va = {c['id']: c for c in (a.get('verdict') or {}).get('checks', [])}
    vb = {c['id']: c for c in (b.get('verdict') or {}).get('checks', [])}
    if not va and not vb:
        return {'judged': False, 'note': 'neither run has been judged'}
    newly_pass, newly_fail, unchanged, appeared, gone = [], [], [], [], []
    for cid in sorted(set(va) | set(vb)):
        x, y = va.get(cid), vb.get(cid)
        if x is None:
            appeared.append(cid)
            continue
        if y is None:
            gone.append(cid)
            continue
        sa, sb = x.get('status'), y.get('status')
        if sa == sb:
            unchanged.append(cid)
        elif sb == 'pass':
            newly_pass.append({'id': cid, 'was': sa, 'readout': y.get('var'), 'value': y.get('value')})
        elif sa == 'pass':
            newly_fail.append({'id': cid, 'now': sb, 'readout': y.get('var'), 'value': y.get('value')})
        else:
            unchanged.append(cid)
    return {'judged': True, 'newly_pass': newly_pass, 'newly_fail': newly_fail,
            'unchanged': len(unchanged), 'appeared': appeared, 'gone': gone,
            'n_a': len(va), 'n_b': len(vb)}


def compare(rid_a: str, rid_b: str, plan: str = 'main', at: str = 'panel',
            eps: float = 0.0, top: int | None = None, root=None) -> dict:
    a, b = runs.read(rid_a, root), runs.read(rid_b, root)
    ident = identity_diff(a, b)
    rows = panel_diff(a, b, plan, at, eps)
    return {'a': rid_a, 'b': rid_b, 'plan': plan, 'at': at,
            'identity': ident,
            'readouts': rows[:top] if top else rows,
            'n_readouts_moved': len(rows),
            'verdict': verdict_diff(a, b)}
