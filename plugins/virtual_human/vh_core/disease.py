"""Bringing the body to a disease state, as one run per card (ADR 0186 point 11).

The D group asks what illness looks like, so its unit of work is a course: an input
held at a clinical dose for a while, the body watched through the phases of the
disease, and then — where the card asks for it — the input withdrawn and the body
watched again. That is one run holding one plan per dose arm plus, where the card
names several inputs that go together, one arm that applies them at once.

What a card can and cannot say in a form code can follow:

  `sustained` is executable. The dose is the value the input is held at, not an
  increment: a card that says `water_safety: 0.1` means the input sits at 0.1 while
  everything else stays at its reference value.

  Taking a dose away has to be written down. A plan segment that ends does not put
  its input back: the engine holds the last level it was given, so a card whose
  exposure runs for five days went on being exposed for the rest of the run, and the
  acute infection card was judged for not clearing an infection it was still being
  given. Every arm now ends with a segment that puts the input back at the body's
  own reference value, which is what withdrawal means.

  `two_stage` is not, yet. Its target is written in prose — "raised until BMI 33,
  reached in the second year, then held" — and a target no code can read is a
  protocol no code can run. Those cards report that, rather than running something
  else and calling it the card.
"""
from __future__ import annotations

import datetime as _dt
import pathlib
import time

from . import assembly, runs, simulate

PLAN_REF = 'ref'
#: How long the body is watched after the perturbation is taken away, when the card
#: gives a withdrawal day. The cards state the recovery time in prose — "back to
#: baseline within 12 months", "24 to 48 h" — so the code gives it a year, which is
#: longer than every recovery any card describes, and reports when each readout
#: actually came back rather than asserting a deadline the card did not write.
WITHDRAWAL_DAYS = 365
#: The horizon of a card whose phases are defined by a readout or a dose rather than
#: by a day. Long enough for a chronic course to settle.
DEFAULT_DAYS = 1825


def arms(card: dict) -> dict:
    """The dose arms of one card: which are executable, and which plan is the main one.

    An input appears once per clinical severity, so several entries naming the same
    variable are that input's arms, and entries naming different variables are
    separate paths — except when each names a different variable and gives exactly
    one dose, which is a card asking for them together: D09 wants unsafe water and
    too little of it at the same time, and either alone is not the card.
    """
    rows = list(card.get('inputs') or [])
    by_var: dict = {}
    unreadable = []
    for r in rows:
        var, dose = r.get('var'), r.get('dose')
        if var is None:
            continue
        if dose is None:
            unreadable.append({'var': var, 'label': r.get('label'),
                               'why': 'the card gives no dose, only a target in prose'})
            continue
        by_var.setdefault(var, []).append(r)

    plans, meta = [], {}
    for var, rs in by_var.items():
        for i, r in enumerate(rs):
            pid = f'{var}@{i}'
            plans.append(pid)
            meta[pid] = {'inputs': {var: float(r['dose'])}, 'days': r.get('days'),
                         'label': r.get('label'), 'arm': var, 'index': i}
    joint = None
    if not unreadable and len(by_var) > 1 and all(len(v) == 1 for v in by_var.values()):
        joint = 'joint'
        rs = [v[0] for v in by_var.values()]
        plans.append(joint)
        meta[joint] = {'inputs': {r['var']: float(r['dose']) for r in rs},
                       'days': next((r.get('days') for r in rs if r.get('days')), None),
                       'label': 'every input of the card at once', 'arm': 'joint', 'index': 0}
    main = joint or (plans[0] if plans else None)
    return {'plans': plans, 'meta': meta, 'main': main, 'unreadable': unreadable,
            'n_inputs': len(rows)}


def horizon(card: dict) -> int:
    """How many days the course is run for, from what the card itself says."""
    end = 0
    for ph in (card.get('phases') or []):
        day = ph.get('day')
        if isinstance(day, dict) and day.get('hi') is not None:
            end = max(end, int(day['hi']))
    for r in (card.get('inputs') or []):
        if r.get('days'):
            end = max(end, int(r['days']))
    wd = (card.get('withdrawal') or {}).get('day')
    if isinstance(wd, (int, float)):
        end = max(end, int(wd))
    return (end or DEFAULT_DAYS) + (WITHDRAWAL_DAYS if withdrawal_day(card) else 0)


def withdrawal_day(card: dict) -> int | None:
    """The day the perturbation is taken away, when the card names one.

    A card may ask for withdrawal with `day: null`, meaning "after the course" rather
    than a date. Then the end of the described course is the withdrawal day, which is
    the only reading that does not invent a number.
    """
    w = card.get('withdrawal')
    if not isinstance(w, dict):
        return None
    if isinstance(w.get('day'), (int, float)):
        return int(w['day'])
    end = 0
    for ph in (card.get('phases') or []):
        day = ph.get('day')
        if isinstance(day, dict) and day.get('hi') is not None:
            end = max(end, int(day['hi']))
    for r in (card.get('inputs') or []):
        if r.get('days'):
            end = max(end, int(r['days']))
    return end or DEFAULT_DAYS


def systems_for_card(card: dict, base=None) -> tuple:
    """The components that read every input of this card, asked of the engine."""
    from . import sweep
    systems = tuple(base or assembly.BASE_SYSTEMS)
    for r in (card.get('inputs') or []):
        var = r.get('var')
        if not var:
            continue
        got = sweep.systems_for(var, base)
        systems = tuple(dict.fromkeys(systems + tuple(got)))
    return systems


def run_card(card: dict, sex: str = 'male', step_days: float = 1.0,
             days: int | None = None, root: pathlib.Path | None = None,
             reuse: bool = True, systems=None) -> dict:
    """Run one disease card. Returns the run, or says why the card cannot be run."""
    cid = card.get('id')
    protocol = (card.get('protocol') or '').strip()
    a = arms(card)
    if protocol != 'sustained':
        return {'card': cid, 'executable': False, 'protocol': protocol,
                'why': (f'the protocol is {protocol!r}, whose target the card states only in prose '
                        f'({(card.get("inputs") or [{}])[0].get("label")!r}); a target no code can '
                        'read is a protocol no code can run'),
                'arms': a}
    if not a['plans']:
        return {'card': cid, 'executable': False, 'protocol': protocol,
                'why': 'no input of the card carries a dose', 'arms': a}

    systems = systems_for_card(card, systems)
    days = int(days or horizon(card))
    wday = withdrawal_day(card)
    root = root or runs.runs_root()

    base = {'energy_intake': 2050.0} if sex == 'female' else {}
    plans = [{'id': PLAN_REF, 'segs': {k: [(1, days, float(v))] for k, v in base.items()}}]
    probe = assembly.assemble(systems, [{'id': PLAN_REF, 'segs': {}}], 1, step_days,
                              scenario_path=root / '_probe' / 'scenario.yaml', name='probe')
    refs = {}
    for pid in a['plans']:
        m = a['meta'][pid]
        segs = {k: [(1, days, float(v))] for k, v in base.items()}
        # The dose runs until the card's own `days`, or until withdrawal, or to the end.
        last = int(m['days']) if m.get('days') else (wday or days)
        last = min(last, days)
        for var, dose in m['inputs'].items():
            segs[var] = [(1, last, float(dose))]
            if last < days:
                # Withdrawal, said explicitly. The input goes back to the body's own
                # reference value rather than being left to the engine's handling of
                # a segment that has run out, which is to hold the last level.
                if var not in refs:
                    refs[var] = float(probe.reference_input(var))
                segs[var].append((last + 1, days, refs[var]))
        plans.append({'id': pid, 'segs': segs})

    preset = {'id': f'disease_{cid}', 'name': f"{cid} {card.get('name')}",
              'systems': systems, 'individual': {'sex': sex}, 'people': [],
              'schedule': {'days': days, 'step_days': step_days, 'readout_day': 90,
                           'inputs': {}}}
    digest = assembly.component_digest(systems)
    identity = runs.make_identity(preset, systems, digest,
                                  [{'id': q['id'], 'segs': {k: [list(s) for s in v]
                                                            for k, v in q['segs'].items()}} for q in plans],
                                  days, step_days, 90, [])
    identity['disease'] = {'card': cid, 'name': card.get('name'), 'protocol': protocol,
                           'sex': sex, 'arms': {p: a['meta'][p] for p in a['plans']},
                           'main': a['main'], 'withdrawal_day': wday,
                           'withdrawn_to': refs,
                           'held_inputs': {k: float(v) for k, v in base.items()}}
    rid = runs.run_id(identity)
    if reuse and (root / rid / 'manifest.json').is_file():
        out = runs.read(rid, root)
        out.update(reused=True, executable=True, card=cid)
        return out

    t0 = time.time()
    started = _dt.datetime.now().astimezone().isoformat(timespec='seconds')
    body = assembly.assemble(systems, plans, days, step_days,
                             scenario_path=root / rid / 'scenario.yaml', name=preset['id'])
    initial = assembly.reference_individual(sex)
    series = {q['id']: body.advance(q['id'], days=days, step_days=step_days,
                                    initial=initial or None) for q in plans}
    panel = simulate.panel_of(series, 90, step_days)
    provenance = {'started_at': started, 'duration_s': round(time.time() - t0, 2),
                  'plans': sorted(series), 'n_states': len(next(iter(series.values()))),
                  'scenario': 'scenario.yaml', 'role': f'disease course of {cid}'}
    runs.write(rid, identity, provenance, series, panel, root)
    return {'dir': str(root / rid), 'run_id': rid, 'identity': identity, 'card': cid,
            'provenance': provenance, 'panel': panel, 'reused': False, 'executable': True}
