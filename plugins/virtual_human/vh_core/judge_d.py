"""Judging a disease course against the D cards (ADR 0186 point 11, requirement R3).

A P check is one number at one day and an S check is a slope over amplitudes; a D
check is neither. A card describes a course in phases — onset, peak, resolution,
chronic — and each phase holds several readouts that should be somewhere in a
clinical interval while that phase lasts. So the unit judged here is one readout in
one phase, and the window is the phase.

Three readings the code makes, each of which could have been made another way:

  Whether a phase is passed by reaching the interval or by ending inside it
  depends on which phase it is, and the expectation file says which is which:
  onset is "the first time the readout crosses the diagnostic threshold" and peak
  is "the worst point of the untreated course", so both are reached — any day of
  the window inside the interval is enough, and asking a peak to hold for the
  whole window would fail a body for recovering. Resolution is "the outcome of
  the natural course" and chronic is a steady state, so both are held — the value
  at the end of the window is what is judged. Reaching, used everywhere, passes a
  readout for crossing an interval on its way past: C-reactive protein ran from 6
  to 93 over the resolution window of the acute infection card, climbing, and was
  passed against "down below 10 by day 10 to 14" because it had been below 10 on
  the first day of the window. The window's own minimum, maximum and end value are
  reported whichever reading is used, so how far off it was stays visible.

  The baseline of `baseline_delta` and `rel_change` is the empty arm of the same
  run on the same day, not a single converged number. An empty body drifts — it
  ages, it settles — and over the five and ten year courses of the chronic cards
  that drift is of the same size as the disease's own effect. Subtracting the
  empty arm on the same day subtracts the drift with it.

  After withdrawal the baseline is the value at the moment of withdrawal, because
  that is what withdrawal is written against: "liver fat down 40 to 80%" means
  down from where it was, not from the reference state.

A cell is one of: pass, fail, marginal (unused here, no D card states a clinically
distinguishable difference), gap (the components have no such variable, or the card
states the expectation only in prose), or no_interval.
"""
from __future__ import annotations

import numpy as _np

#: How close to the empty arm counts as "back to baseline" when reporting a recovery
#: time. No card gives this number — the cards say "back to baseline in 24 to 48 h"
#: and leave "baseline" undefined — so this is the report's own reading and is
#: labelled as such wherever it appears. It decides nothing: no cell passes or fails
#: on it.
RECOVERY_BAND = 0.05
#: Which phases are passed by reaching the interval, and which by ending inside it.
#: The names come from the expectation file's own definition of the four phases.
REACHED = ('onset', 'peak', 'withdrawal')
HELD = ('resolution', 'chronic')


def _col(series: dict, plan: str, var: str):
    cols = series.get(plan) or {}
    col = cols.get(var)
    return None if col is None else _np.asarray(col, dtype=float)


def _idx(day: float, step_days: float, n: int) -> int:
    return max(0, min(int(round(float(day) / step_days)) - 1, n - 1))


def _criterion(e: dict) -> tuple:
    """Which of the three mutually exclusive criteria this cell is written in."""
    if isinstance(e.get('baseline_delta'), dict):
        return 'baseline_delta', e['baseline_delta']
    if isinstance(e.get('rel_change'), dict):
        return 'rel_change', e['rel_change']
    if e.get('lo') is not None or e.get('hi') is not None:
        return 'absolute', {'lo': e.get('lo'), 'hi': e.get('hi')}
    return 'prose', {}


def _inside(x, lo, hi) -> bool:
    if lo is not None and x < float(lo):
        return False
    if hi is not None and x > float(hi):
        return False
    return True


def _distance(x, lo, hi) -> float:
    if lo is not None and x < float(lo):
        return float(lo) - x
    if hi is not None and x > float(hi):
        return x - float(hi)
    return 0.0


def phase_window(phase: dict, card: dict, series: dict, main: str, step_days: float) -> dict:
    """The slice of the course this phase is about.

    A phase dated by day is that stretch of the main arm. A phase with `day: null` is
    defined by the expectation file as a state rather than a date — a stage of chronic
    kidney disease is where the filtration rate is, a subclinical thyroid is where the
    severity input is — so the window is found by looking for the state: the first
    readout of the phase that has an absolute interval and exists in the run becomes
    the defining readout, and the window is the days, in any arm, where it is inside
    that interval. Reading the prose of the phase's note would be the other way, and
    prose is not something a judge should depend on.
    """
    day = phase.get('day')
    if isinstance(day, dict) and day.get('lo') is not None:
        n = len(next(iter((series.get(main) or {}).values()), []))
        i = _idx(day['lo'], step_days, n)
        j = min(n, _idx(day.get('hi') or day['lo'], step_days, n) + 1)
        return {'plan': main, 'lo': i, 'hi': max(j, i + 1), 'by': 'day',
                'days': [float(day['lo']), float(day.get('hi') or day['lo'])]}
    # The card may name the readout that dates the phase. Where it does, that one is
    # used and no other: the fallback below takes the first expectation with an interval,
    # which can pick out a readout that does not date anything medically — the stages of
    # chronic kidney disease are filtration rates, and the fallback once dated its G3b
    # stage by uric acid because the filtration rate had not got there.
    rows = list(phase.get('expect') or [])
    named = (phase.get('dated_by') or '').strip()
    if named:
        rows = [e for e in rows if e.get('var') == named] or [{'var': named}]
    tried = []
    for e in rows:
        kind, band = _criterion(e)
        if kind != 'absolute':
            continue
        var = e.get('var')
        # The defining readout has to be one the components actually have. The thyroid
        # card opens its subclinical phase with thyrotropin, which the body does not
        # carry; taking that as the definition left the whole phase unjudged and
        # reported as "this phase never happens", which is a statement about the
        # expectation file, not about the body.
        if all(_col(series, plan, var) is None for plan in series):
            tried.append(f'{var} (the components have no such readout)')
            continue
        for plan in [main] + [p for p in series if p not in (main, 'ref')]:
            col = _col(series, plan, var)
            if col is None:
                continue
            ok = _np.where([_inside(float(v), band.get('lo'), band.get('hi')) for v in col])[0]
            if not ok.size:
                continue
            # A phase defined by a state is a moment, not a stretch. The expectation
            # file dates onset at the first crossing of the threshold, peak at the
            # worst point of the untreated course, and chronic at a steady state, so
            # each picks out one day. Taking the whole stretch instead lets a card
            # pass for passing through: the thyroid peak held its defining interval
            # for 1821 days, over which the body's weight climbed from 0.06 to 26 kg
            # above the empty arm and so went through the 2 to 5 kg the card wants.
            name = (phase.get('name') or '').strip()
            if name == 'peak':
                ref = _col(series, 'ref', var)
                dev = _np.abs(col - ref) if ref is not None else _np.abs(col)
                k = int(ok[int(_np.argmax(dev[ok]))])
            elif name in HELD:
                k = int(ok[-1])
            else:
                k = int(ok[0])
            return {'plan': plan, 'lo': k, 'hi': k + 1, 'by': 'readout',
                    'defined_by': var, 'dated_by_the_card': bool(named), 'band': [band.get('lo'), band.get('hi')],
                    'picked': ('the worst day of the phase' if name == 'peak' else
                               'the last day of the phase' if name in HELD else
                               'the first day of the phase'),
                    'days': [float((k + 1) * step_days), float((k + 1) * step_days)]}
        tried.append(f'{var} (no arm brings it into {band.get("lo")} to {band.get("hi")})')
    if tried:
        return {'plan': main, 'lo': None, 'hi': None, 'by': 'readout',
                'dated_by_the_card': bool(named),
                'why': 'this phase is dated by a state and no readout of it dates one: '
                       + '; '.join(tried)}
    return {'plan': main, 'lo': None, 'hi': None, 'by': 'none',
            'why': 'the phase is dated by neither a day nor a readout with an interval'}


def _cell(e: dict, cid: str, phase_name: str, win: dict, series: dict,
          step_days: float, ref_plan: str = 'ref', rebase: int | None = None) -> dict:
    """Judge one readout in one phase."""
    var = e.get('var')
    kind, band = _criterion(e)
    row = {'id': f'{cid}.{phase_name}.{var}', 'of': cid, 'group': 'D', 'phase': phase_name,
           'var': var, 'criterion': kind, 'note': e.get('note')}
    if kind == 'prose':
        return dict(row, status='gap',
                    note=f'the card states this one in prose, not as an interval: {e.get("note")}')
    row.update(lo=band.get('lo'), hi=band.get('hi'))
    if win.get('lo') is None:
        return dict(row, status='gap', note=win.get('why'))
    col = _col(series, win['plan'], var)
    if col is None:
        return dict(row, status='gap', plan=win['plan'],
                    note=f'the components have no readout {var}')
    cut = col[win['lo']:win['hi']]
    row['plan'] = win['plan']
    if kind == 'absolute':
        vals = cut
    else:
        ref = _col(series, ref_plan, var)
        if ref is None:
            return dict(row, status='gap',
                        note=f'this one is relative and the empty arm has no readout {var}')
        if rebase is not None:
            # After withdrawal the comparison is with the moment of withdrawal.
            b = float(col[min(rebase, col.size - 1)])
            row['baseline'] = b
            row['baseline_at'] = 'the day the perturbation was withdrawn'
            base = _np.full(cut.shape, b)
        else:
            base = ref[win['lo']:win['hi']]
            row['baseline'] = float(base[-1]) if base.size else None
            row['baseline_at'] = 'the empty arm of the same run, day by day'
        if kind == 'baseline_delta':
            vals = cut - base
        else:
            with _np.errstate(divide='ignore', invalid='ignore'):
                vals = _np.where(base != 0, (cut - base) / _np.where(base != 0, base, 1.0), _np.nan)
    vals = _np.asarray(vals, dtype=float)
    finite = vals[_np.isfinite(vals)]
    if finite.size == 0:
        return dict(row, status='gap', note='the readout is not finite over this phase')
    row.update(window_min=float(finite.min()), window_max=float(finite.max()),
               window_end=float(finite[-1]),
               window_days=[float((win['lo'] + 1) * step_days), float(win['hi'] * step_days)])
    held = phase_name in HELD
    row['read_as'] = 'held to the end of the phase' if held else 'reached somewhere in the phase'
    cand = [float(finite[-1])] if held else [float(v) for v in finite]
    hits = [v for v in cand if _inside(v, band.get('lo'), band.get('hi'))]
    if hits:
        return dict(row, status='pass', hit_days=len(hits))
    row['over'] = min(_distance(v, band.get('lo'), band.get('hi')) for v in cand)
    row['status'] = 'fail'
    # A cell can fail two quite different ways, and a verdict that does not tell them
    # apart sends the next round after the wrong thing. If the readout does reach the
    # interval, only on another day, the size is right and the timing is not: the
    # acute infection card wants C-reactive protein at 60 to 200 on days 2 to 4 and
    # the body peaks at 127 on day 6 — the amount a clinic would see, four days late.
    whole = _whole(col, series, ref_plan, var, kind, rebase)
    if whole is not None:
        # Only a later day counts as a timing fault. An interval written as a return to
        # baseline — fever back to within 0.2, infection load back to zero — is
        # satisfied trivially on day one, before the illness starts, and reporting
        # that as "reaches it 13 days early" would be noise dressed as a finding.
        ok = _np.where([_inside(float(v), band.get('lo'), band.get('hi')) for v in whole])[0]
        after = [int(k) for k in ok if (k + 1) * step_days > row['window_days'][1]]
        if after:
            lo_d = float((after[0] + 1) * step_days)
            row['reaches_it_on_day'] = lo_d
            row['late_by_days'] = lo_d - row['window_days'][1]
            row['why'] = ('the size is inside the interval, later than the card asks: the card '
                          f"wants it between day {row['window_days'][0]:g} and "
                          f"{row['window_days'][1]:g} and the body is there on day {lo_d:g}")
        elif ok.size:
            row['why'] = ('the readout is inside this interval only before the phase, which a '
                          'return-to-baseline interval is on day one anyway')
        else:
            row['why'] = 'the readout never reaches this interval on any day of the course'
    return row


def _whole(col, series: dict, ref_plan: str, var: str, kind: str, rebase):
    """The same criterion over the whole course, for telling size apart from timing."""
    if kind == 'absolute':
        return col
    ref = _col(series, ref_plan, var)
    if ref is None or rebase is not None:
        return None
    if kind == 'baseline_delta':
        return col - ref
    with _np.errstate(divide='ignore', invalid='ignore'):
        return _np.where(ref != 0, (col - ref) / _np.where(ref != 0, ref, 1.0), _np.nan)


def recovery(card: dict, series: dict, main: str, wday: int, step_days: float) -> list:
    """When each readout of the withdrawal section came back, as a reported fact.

    Every withdrawal expectation of several cards is prose — "back to baseline in 24
    to 48 h", "clears within days" — which cannot be judged. It can still be
    measured: the day the readout first comes within RECOVERY_BAND of the empty arm,
    and whether it ever does. Reported, never counted.
    """
    out = []
    n = len(next(iter((series.get(main) or {}).values()), []))
    i0 = _idx(wday, step_days, n)
    for e in ((card.get('withdrawal') or {}).get('expect') or []):
        var = e.get('var')
        col, ref = _col(series, main, var), _col(series, 'ref', var)
        if col is None or ref is None:
            out.append({'var': var, 'measured': False,
                        'why': f'the components have no readout {var}'})
            continue
        at_w = float(col[i0])
        tail, rtail = col[i0:], ref[i0:]
        # Where the empty arm sits at zero — an infection burden, an excess — a relative
        # gap has nothing to divide by, and dividing anyway reports a readout that fell
        # to 1e-139 as never having come back. There the band is read against the
        # departure at withdrawal instead.
        with _np.errstate(divide='ignore', invalid='ignore'):
            d0 = abs(float(tail[0] - rtail[0])) if tail.size else 0.0
            denom = _np.where(rtail != 0, _np.abs(rtail), (d0 if d0 else _np.nan))
            gap = _np.abs(tail - rtail) / denom
        back = _np.where(gap <= RECOVERY_BAND)[0]
        # A readout the illness never moved is within the band on the day of
        # withdrawal, so "recovered immediately" would be the wrong thing to report
        # about it: the dehydration card moves body weight by 0.08% and the honest
        # statement is that it never left, not that it came straight back.
        never_left = bool(gap.size and float(gap[0]) <= RECOVERY_BAND)
        out.append({'var': var, 'measured': True, 'at_withdrawal': at_w,
                    'never_left_the_band': never_left,
                    'departure_at_withdrawal': (float(gap[0]) if gap.size else None),
                    'end': float(tail[-1]), 'reference_end': float(rtail[-1]),
                    'came_back_on_day': (float((i0 + int(back[0]) + 1) * step_days)
                                         if back.size else None),
                    'band': RECOVERY_BAND, 'band_is': "the report's reading, not the card's",
                    'note': e.get('note')})
    return out


def timing(card: dict, series: dict, main: str, step_days: float) -> list:
    """When each readout of the card peaked, and how fast it came back down.

    The acute infection card asks for this outright — "report the model's time to
    peak and half-life for C-reactive protein against the clinical 24 to 48 h and 19
    h" — and it is worth having for every card, because a readout can be the right
    size at the wrong time and an interval judged inside a phase window cannot see
    that. Time to peak is the day the departure from the empty arm is largest; the
    half-life is the days from there until that departure has halved. Reported,
    never counted: no cell passes or fails on it.
    """
    want, out = [], []
    for ph in (card.get('phases') or []):
        for e in (ph.get('expect') or []):
            if e.get('var') and e['var'] not in want:
                want.append(e['var'])
    for var in want:
        col, ref = _col(series, main, var), _col(series, 'ref', var)
        if col is None or ref is None:
            continue
        dev = col - ref
        k = int(_np.argmax(_np.abs(dev)))
        top = float(dev[k])
        if abs(top) < 1e-9:
            out.append({'var': var, 'moved': False})
            continue
        tail = _np.abs(dev[k:])
        back = _np.where(tail <= abs(top) / 2.0)[0]
        out.append({'var': var, 'moved': True,
                    'peak_day': float((k + 1) * step_days), 'peak_departure': top,
                    'half_life_days': (float(int(back[0]) * step_days) if back.size else None),
                    'still_above_half_at_end': not bool(back.size)})
    return out


def judge_card(card: dict, run: dict, series: dict, step_days: float = 1.0) -> dict:
    """One disease card against one course run."""
    cid = card.get('id')
    dis = (run.get('identity') or {}).get('disease') or {}
    main = dis.get('main') or next((p for p in series if p != 'ref'), None)
    wday = dis.get('withdrawal_day')
    cells, phases = [], []
    for ph in (card.get('phases') or []):
        name = ph.get('name') or '?'
        win = phase_window(ph, card, series, main, step_days)
        phases.append({'phase': name, 'window': win, 'note': ph.get('note')})
        for e in (ph.get('expect') or []):
            cells.append(_cell(e, cid, name, win, series, step_days))
    wcells = []
    if wday and (card.get('withdrawal') or {}).get('expect'):
        n = len(next(iter((series.get(main) or {}).values()), []))
        i0 = _idx(wday, step_days, n)
        win = {'plan': main, 'lo': i0, 'hi': n, 'by': 'withdrawal',
               'days': [float(wday), float(n * step_days)]}
        for e in ((card.get('withdrawal') or {}).get('expect') or []):
            wcells.append(_cell(e, cid, 'withdrawal', win, series, step_days, rebase=i0))
    # A solved protocol is part of the verdict, not a detail of the run: a chronic
    # card's phases are read off a body held at a target, so whether the hold actually
    # held belongs on the face of the result.
    notes, solutions = [], (dis.get('solutions') or {})
    for u in (dis.get('not_applied') or []):
        notes.append(f"the protocol was not applied in full: {u.get('var')} "
                     f"({u.get('label')}) — {u.get('why')}, so whatever it drives was not "
                     'raised and an attribution that rests on it is not settled')
    for var, sol in solutions.items():
        t = sol.get('target') or {}
        notes.append(f"{var} was solved for, not dosed: {sol.get('first'):.1f} brings "
                     f"{t.get('var')} to {sol.get('reached'):.4g} by day {sol.get('by_day')} "
                     f"(the card asks for {t.get('value')})")
        if sol.get('maintenance') is not None:
            if sol.get('maintenance_solved'):
                notes.append(f"{var} maintenance {sol['maintenance']:.1f}, energy balance "
                             f"{sol.get('energy_balance_ma'):+.2f} kcal a day over the held "
                             f"stretch, mass drift {sol.get('weight_drift_kg'):+.2f} kg")
            else:
                notes.append(f"WARNING: the maintenance level of {var} did not converge — "
                             f"{sol.get('maintenance_why')}; the body drifts "
                             f"{sol.get('weight_drift_kg'):+.2f} kg over the held stretch, so a "
                             'phase read off this course is reading the input as well as the illness')
    counts = {'pass': 0, 'fail': 0, 'marginal': 0, 'gap': 0, 'no_interval': 0}
    for c in cells + wcells:
        counts[c['status']] += 1
    judged = counts['pass'] + counts['fail'] + counts['marginal']
    # A phase the body never reaches is not a gap in the components and not something
    # to pass for. The kidney card asks the body through three stages of falling
    # filtration and over thirty years of held obesity it reaches the first; counting
    # only the cells would have reported that card as passing on the two cells of the
    # one phase that happened, which is the "unjudged therefore fine" answer again.
    missed = [p['phase'] for p in phases
              if p['window'].get('lo') is None and p['window'].get('by') == 'readout']
    return {'card': cid, 'name': card.get('name'), 'group': 'D',
            'counts_toward_pass': bool(card.get('counts_toward_pass')),
            'protocol': card.get('protocol'), 'arms': dis.get('arms'), 'main': main,
            'withdrawal_day': wday, 'phases': phases, 'cells': cells,
            'solutions': solutions, 'notes': notes, 'phases_never_reached': missed,
            'withdrawal_cells': wcells, 'counts': counts, 'judged': judged,
            'status': ('fail' if (counts['fail'] or missed) else
                       'pass' if judged else 'not judged'),
            'run_id': run.get('run_id'), 'defect_predicted': card.get('defect_predicted'),
            'card_note': card.get('note'),
            'timing': timing(card, series, main, step_days), 'timing_arm': main,
            'recovery': (recovery(card, series, main, wday, step_days)
                         if wday and (card.get('withdrawal') or {}).get('expect') else [])}


def not_run(card: dict, why: dict) -> dict:
    """A card whose protocol the code cannot follow, said plainly rather than skipped."""
    n = sum(len(ph.get('expect') or []) for ph in (card.get('phases') or []))
    n += len(((card.get('withdrawal') or {}).get('expect') or []))
    return {'card': card.get('id'), 'name': card.get('name'), 'group': 'D',
            'counts_toward_pass': bool(card.get('counts_toward_pass')),
            'protocol': card.get('protocol'), 'status': 'not run', 'judged': 0,
            'counts': {'pass': 0, 'fail': 0, 'marginal': 0, 'gap': n, 'no_interval': 0},
            'cells': [], 'withdrawal_cells': [], 'phases': [], 'recovery': [], 'timing': [],
            'solutions': why.get('solutions') or {}, 'notes': [], 'phases_never_reached': [],
            'why': why.get('why'), 'arms': (why.get('arms') or {}).get('meta'),
            'card_note': card.get('note')}


def summarize(verdicts: list) -> dict:
    """The D group as a whole, with the two tiers the cards themselves ask for.

    Six of the nine cards carry `counts_toward_pass: false`: they stand for a hole in
    the treatment side — no drug input exists for them — and the expectation file says
    to record them separately rather than let them decide the requirement. Keeping one
    total over all nine would either fail the requirement for a hole already known, or
    hide the hole. So both are reported, and the requirement reads the first.
    """
    tiers: dict = {}
    for tier in ('counted', 'recorded'):
        rows = [v for v in verdicts if v['counts_toward_pass'] == (tier == 'counted')]
        c = {k: sum(v['counts'][k] for v in rows) for k in
             ('pass', 'fail', 'marginal', 'gap', 'no_interval')}
        tiers[tier] = {'cards': [v['card'] for v in rows], 'n_cards': len(rows),
                       'counts': c, 'judged': c['pass'] + c['fail'] + c['marginal'],
                       'cards_failing': [v['card'] for v in rows if v['status'] == 'fail'],
                       'phases_never_reached': {v['card']: v['phases_never_reached'] for v in rows
                                                if v.get('phases_never_reached')},
                       'cards_not_run': [v['card'] for v in rows if v['status'] == 'not run']}
    counted = tiers['counted']
    return {'group': 'D', 'tiers': tiers, 'counts': counted['counts'],
            'judged': counted['judged'], 'n': len(verdicts),
            'status': 'pass' if counted['counts']['fail'] == 0 and counted['judged'] else 'fail',
            'cards': verdicts}
