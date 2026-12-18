"""Check the grid against the climate shocks the points record: for each recorded year, is the cell of the point dry,
wet or cold enough in the grid in that year or the year before or after, and how often is it so in any year.

Usage: python plugins/history/check_shock_years.py
Reads calibration/points.yaml, the grid and the thresholds of mechanisms/climate_to_inputs.yaml; writes
calibration/report_shock_years.yaml. A hit rate well above the base rate means the grid sees the recorded shocks.
"""
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_point import load_grid, nearest, mechanism, ROOT  # noqa: E402

TOLERANCE = 1   # years before or after


def main():
    head, cells, data = load_grid()
    params = mechanism().declared   # the parameters of the mechanisms as the engine loads them
    y0 = head['years'][0]
    flag = {
        'dry': lambda d, w: d < -params['dry_threshold'],
        'wet': lambda d, w: d > params['wet_threshold'],
        'cold': lambda d, w: w < -params['cold_threshold'],
    }
    pts = yaml.safe_load((ROOT / 'calibration' / 'points.yaml').read_text(encoding='utf-8'))['points']
    rows, hits, total, base_sum = [], 0, 0, 0.0
    for p in pts:
        c = nearest(cells, p['lon'], p['lat'])
        ci = int(c['cell'])
        d = data['dryness'][0][ci].astype(float) * data['dryness'][1]
        w = data['warmth'][0][ci].astype(float) * data['warmth'][1]
        for ev in p['events']:
            f = flag[ev['kind']]
            series = np.array([f(a, b) for a, b in zip(d, w)])
            near = np.convolve(series, np.ones(2 * TOLERANCE + 1), mode='same') > 0
            base = float(near.mean())
            for y in ev['years']:
                k = y - y0
                hit = bool(near[k])
                hits += hit
                total += 1
                base_sum += base
                rows.append({'point': p['point'], 'kind': ev['kind'], 'year': y, 'cell': ci, 'hit': hit,
                             'dryness_z': round(float(d[k]), 2), 'warmth_z': round(float(w[k]), 2),
                             'base_rate': round(base, 3)})
    report = {
        'format': 'history.report_shock_years/v1',
        'thresholds': {'dry': -params['dry_threshold'], 'wet': params['wet_threshold'], 'cold': -params['cold_threshold'], 'tolerance_years': TOLERANCE},
        'summary': {'recorded_years': total, 'hits': hits, 'hit_rate': round(hits / total, 3), 'base_rate': round(base_sum / total, 3)},
        'years': rows,
    }
    out = ROOT / 'calibration' / 'report_shock_years.yaml'
    out.write_text(yaml.safe_dump(report, sort_keys=False, width=1000), encoding='utf-8')
    print(report['summary'])
    for r in rows:
        print(f"{r['point']:20s} {r['kind']:4s} {r['year']}  hit={r['hit']!s:5s} dry {r['dryness_z']:+.2f} warm {r['warmth_z']:+.2f} base {r['base_rate']:.2f}")


if __name__ == '__main__':
    main()
