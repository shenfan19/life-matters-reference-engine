"""Judging a run against the expectations (ADR 0185 point 6, ADR 0186 point 4).

The expectations are data in the model library; this is the code that compares a
run with them. Neither side holds both: nothing here states what a readout should
be, and nothing in the expectation files decides whether a run passed.

A verdict on one check is one of:
    pass        inside the expected interval
    fail        outside it by more than the clinically distinguishable lower bound
    marginal    outside it, but by less than that bound — not a difference a clinic
                could see, recorded rather than counted against the requirement
    gap         the component library has no such variable, so nothing can be judged
    no_interval the card states no interval
"""
from __future__ import annotations

import math
import pathlib

import numpy as _np
import yaml

from . import assembly

GROUPS = ('p', 's', 'd')


def spec_dir() -> pathlib.Path:
    return assembly._models_dir() / 'test_validation/human_body_realism'


def load_spec(group: str) -> list:
    f = spec_dir() / f'vh_expect_{group}.yaml'
    if not f.is_file():
        raise RuntimeError(f'the expectations of group {group.upper()} are not in the library yet: {f}')
    return yaml.safe_load(f.read_text(encoding='utf-8')) or []


def _value(card: dict, panel: dict):
    """The readout of one P card: a component variable, or a derived expression."""
    var, expr = card.get('var'), card.get('derived')
    if var:
        d = panel.get(var)
        return (d or {}).get('panel'), var
    if expr:
        names = {k: v.get('panel') for k, v in panel.items()}
        try:
            return float(eval(expr, {'__builtins__': {}}, {**_SAFE, **names})), expr   # noqa: S307
        except Exception:
            return None, expr
    return None, None


def _band(card: dict, sex: str) -> dict | None:
    """The expected interval for this individual.

    A card gives a female interval only where the literature reports one that differs;
    where it does not, the female individual is judged against the male interval,
    which is what the expectation file means by carrying it over. Falling through to
    'no interval' instead would quietly leave most of the female panel unjudged and
    report it as passing.
    """
    own = card.get('female') if sex == 'female' else card.get('male')
    if isinstance(own, dict) and own.get('lo') is not None:
        return dict(own, _from=sex)
    b = card.get('male')
    return dict(b, _from='male') if isinstance(b, dict) and b.get('lo') is not None else None


def _one(card: dict, cid: str, panel: dict, sex: str, baseline: dict | None) -> dict:
    """Judge one card, or one part of a card that holds several variables."""
    row = {'id': cid, 'group': 'P', 'system': card.get('system'),
           'var': card.get('var') or card.get('derived'), 'unit': card.get('unit')}
    if card.get('gap') or not (card.get('var') or card.get('derived')):
        return dict(row, status='gap', note=card.get('gap') or 'the card names no variable')
    value, name = _value(card, panel)
    row['value'] = value
    if value is None:
        return dict(row, status='gap', note=f'the run has no readout {name}')
    band = _band(card, sex)
    mdd = card.get('mdd')
    mdd = float(mdd) if mdd is not None else 0.0
    # A bound written as `relative` is a fraction of the reference value, which is the
    # converged value of the empty run, never the value a component declares.
    if (card.get('mdd_unit') or '').strip() == 'relative':
        ref = (baseline or {}).get(card.get('var') or '', {}).get('panel')
        if ref is None:
            ref, _ = _value(card, baseline or {})
        if ref is None:
            return dict(row, status='gap', mdd=mdd,
                        note='this card is relative to the reference value and no baseline run was given')
        row['reference'] = ref
        drift = value - ref
        row['drift'] = drift
        row['drift_rel'] = (drift / ref) if ref else None
        limit = abs(mdd * ref)
        row['mdd'] = limit
        row['status'] = 'pass' if abs(drift) <= limit else 'fail'
        if row['status'] == 'fail':
            row['over'] = abs(drift) - limit
            row['over_mdd'] = (abs(drift) / limit) if limit else None
        return row
    if not band:
        return dict(row, status='no_interval', mdd=mdd)
    lo, hi = float(band['lo']), float(band['hi'])
    row.update(lo=lo, hi=hi, mdd=mdd)
    if band.get('_from') != sex:
        # The card gives no interval for this individual, so the other one's is used.
        # Said out loud: for body composition and metabolic rate that carry-over is
        # not a judgement of the body, it is a hole in the expectations.
        row['band_from'] = band.get('_from')
    if lo <= value <= hi:
        row['status'] = 'pass'
        return row
    out = (lo - value) if value < lo else (value - hi)
    row['over'] = out
    row['over_mdd'] = (out / mdd) if mdd else None
    row['status'] = 'fail' if (mdd and out > mdd) or not mdd else 'marginal'
    return row


def judge_p(panel: dict, sex: str = 'male', spec: list | None = None,
            baseline: dict | None = None, series: dict | None = None,
            step_days: float = 1.0) -> dict:
    """The resting panel of one run against the P cards.

    `baseline` is the panel of the empty run, needed by the cards whose criterion is
    a drift from the reference value rather than an absolute interval.
    """
    spec = spec if spec is not None else load_spec('p')
    checks, counts = [], {'pass': 0, 'fail': 0, 'marginal': 0, 'gap': 0, 'no_interval': 0}
    for card in spec:
        cid = card.get('id')
        # A card that holds several variables is judged variable by variable: one
        # part failing is not the same as the card failing, and summing them hides it.
        if card.get('parts'):
            for part in card['parts']:
                merged = {**{k: v for k, v in card.items() if k not in ('parts', 'var', 'derived')}, **part}
                sub = _one(merged, f"{cid}.{part.get('var') or part.get('derived')}", panel, sex, baseline)
                sub['of'] = cid
                checks.append(sub)
                counts[sub['status']] += 1
            continue
        if card.get('checks'):
            for ch in card['checks']:
                sub = _closure(card, ch, cid, panel, series, step_days)
                checks.append(sub)
                counts[sub['status']] += 1
            continue
        row = _one(card, cid, panel, sex, baseline)
        ident = card.get('identity')
        if row['status'] != 'gap' and isinstance(ident, dict) and ident.get('expr'):
            names = {k: v.get('panel') for k, v in panel.items()}
            try:
                rhs = float(eval(ident['expr'], {'__builtins__': {}}, {**_SAFE, **names}))   # noqa: S307
                rel = abs(row['value'] - rhs) / abs(rhs) if rhs else math.inf
                tol = float(ident.get('rel_tol', 0.01))
                row['identity'] = {'expr': ident['expr'], 'rhs': rhs, 'rel_err': rel,
                                   'rel_tol': tol, 'pass': rel <= tol}
                if not row['identity']['pass'] and row['status'] == 'pass':
                    row['status'] = 'fail'
            except Exception as e:
                row['identity'] = {'expr': ident['expr'], 'error': str(e)}
        checks.append(row)
        counts[row['status']] += 1
    return {'group': 'P', 'sex': sex, 'counts': counts, 'checks': checks,
            'n': len(spec), 'judged': counts['pass'] + counts['fail'] + counts['marginal']}


# The small language a conservation check is written in. A bare name is the readout,
# `delta_x` its change over the window, `drift(x)` the same said the other way, `sum(e)`
# a sum over the window, `days` the length of the window and `step` the step size.
# A check that needs the whole series cannot be judged from the panel alone, which is
# why `judge_p` takes the series as well.
def _emax(*a):
    """`max` over arrays means element by element, the way a clip is written."""
    if any(isinstance(x, _np.ndarray) for x in a):
        out = a[0]
        for x in a[1:]:
            out = _np.maximum(out, x)
        return out
    return max(*a) if len(a) > 1 else max(a[0])


def _emin(*a):
    if any(isinstance(x, _np.ndarray) for x in a):
        out = a[0]
        for x in a[1:]:
            out = _np.minimum(out, x)
        return out
    return min(*a) if len(a) > 1 else min(a[0])


_SAFE = {'abs': abs, 'min': _emin, 'max': _emax, 'sum': _np.sum, 'len': len, 'round': round}


def _window(series: dict, window, step_days: float):
    """The slice of every series this check is about, and the window's length in days."""
    if not series:
        return {}, 0.0
    n = len(next(iter(series.values())))
    if not window:
        i, j = 0, n
    elif len(window) == 1:
        i, j = 0, min(n, int(round(float(window[0]) / step_days)))
    else:
        i = max(0, int(round(float(window[0]) / step_days)) - 1)
        j = min(n, int(round(float(window[1]) / step_days)))
    i, j = min(i, n - 1), max(j, min(i + 1, n))
    return {v: col[i:j] for v, col in series.items()}, (j - i) * step_days


def _env(cut: dict, days: float, step_days: float) -> dict:
    env = dict(_SAFE)
    env.update({'days': days, 'step': step_days, 'step_days': step_days})
    for v, col in cut.items():
        arr = _np.asarray(col, dtype=float)
        env[v] = arr
        env[f'delta_{v}'] = float(arr[-1] - arr[0]) if arr.size else 0.0
    env['drift'] = lambda x: (float(_np.asarray(x)[-1] - _np.asarray(x)[0])
                              if _np.asarray(x).size else 0.0)
    return env


def _reduce(x, how: str):
    """A check compares numbers, so a series is reduced: the strictest reading for an
    absolute bound is its largest magnitude, and for a ratio it is the end of the window."""
    if isinstance(x, (list, tuple, _np.ndarray)):
        a = _np.asarray(x, dtype=float)
        if a.size == 0:
            return None
        return float(_np.max(_np.abs(a))) if how == 'abs' else float(a[-1])
    return float(x)


def _closure(card: dict, ch: dict, cid: str, panel: dict, series: dict | None = None,
             step_days: float = 1.0) -> dict:
    """A conservation check: two expressions that must agree, judged on its own."""
    name = ch.get('name') or 'closure'
    row = {'id': f'{cid}.{name}', 'of': cid, 'group': 'P', 'system': card.get('system'),
           'var': ch.get('lhs'), 'unit': ch.get('unit')}
    status = (ch.get('status') or '').strip()
    if status and status != 'active':
        # The card says outright that this one waits on a variable the components do
        # not have. That is a gap of the body, not a failure to evaluate.
        return dict(row, status='gap', note=status)
    if ch.get('lhs') is None:
        return dict(row, status='gap', note='the check states no left-hand side')
    cut, days = _window(series or {v: [d.get('panel')] for v, d in panel.items()},
                        ch.get('window_days'), step_days)
    env = _env(cut, days, step_days)
    how = 'abs' if ch.get('abs_max') is not None else 'end'
    try:
        lhs = _reduce(eval(str(ch['lhs']), {'__builtins__': {}}, env), how)      # noqa: S307
    except SyntaxError:
        return dict(row, status='gap',
                    note=f"the left-hand side is prose, not an expression: {ch['lhs']}")
    except Exception as e:
        return dict(row, status='gap', note=f'cannot evaluate the left-hand side: {e}')
    row['value'] = lhs
    if ch.get('abs_max') is not None:
        lim = float(ch['abs_max'])
        row.update(abs_max=lim, status='pass' if abs(lhs) <= lim else 'fail')
        if row['status'] == 'fail':
            row['over'] = abs(lhs) - lim
        return row
    try:
        rhs = _reduce(eval(str(ch['rhs']), {'__builtins__': {}}, env), how)      # noqa: S307
    except SyntaxError:
        return dict(row, status='gap',
                    note=f"the right-hand side is prose, not an expression: {ch['rhs']}")
    except Exception as e:
        return dict(row, status='gap', note=f'cannot evaluate the right-hand side: {e}')
    tol = float(ch.get('rel_tol', 0.01))
    rel = abs(lhs - rhs) / abs(rhs) if rhs else math.inf
    row.update(rhs=rhs, delta=lhs - rhs, rel_err=rel, rel_tol=tol,
               status='pass' if rel <= tol else 'fail')
    return row


def requirement_lines(verdict: dict) -> list:
    """One line per requirement, for the top of the page and the top of a report."""
    out = []
    for group, req, label in (('P', 'R1', 'resting physiology and perturbation discipline'),
                              ('S', 'R2', 'robustness and clear change'),
                              ('D', 'R3', 'medically recognisable change under illness')):
        c = (verdict.get('groups') or {}).get(group, {}).get('counts')
        if not c:
            out.append({'requirement': req, 'group': group, 'label': label, 'status': 'not run'})
            continue
        judged = c['pass'] + c['fail'] + c['marginal']
        out.append({'requirement': req, 'group': group, 'label': label,
                    'status': 'pass' if c['fail'] == 0 else 'fail',
                    'passed': c['pass'], 'failed': c['fail'], 'marginal': c['marginal'],
                    'gap': c['gap'], 'judged': judged})
    return out
