"""Report how the active dimensions cover the grid: for each, the share of cells and years with a value from a source,
from a rule, or from a region, and where the sources stop. The admission rule of dimensions.yaml asks for a value
everywhere; this report shows what that value rests on.

Usage: python plugins/history/report_coverage.py
Writes models_bin/grid/report_coverage.yaml.
"""
import json
from pathlib import Path

import numpy as np
import yaml

import history_eval as H

GRID = H.GRID
ROOT = GRID


def main():
    head = json.loads((GRID / 'grid.json').read_text(encoding='utf-8'))
    dims = yaml.safe_load((ROOT / 'dimensions.yaml').read_text(encoding='utf-8'))['dimensions']
    n, (y0, y1) = head['cells'], head['years']
    years = y1 - y0 + 1
    out = {'format': 'history.report_coverage/v1', 'cells': n, 'years': [y0, y1], 'dimensions': {}}
    for name, d in dims.items():
        if d.get('status') != 'active':
            continue
        row = {'kind': d['kind'], 'evidence': d.get('evidence')}
        if name in head.get('yearly', {}):
            meta = head['yearly'][name]
            a = np.fromfile(GRID / meta['file'], dtype=np.int8).reshape(n, years)
            row['from'] = meta['source']
            if 'coverage' in meta:
                touched = int((a != 0).any(axis=1).sum())
                row['cells_with_any_record'] = touched
                row['cell_years_recorded'] = int((a != 0).sum())
                row['elsewhere'] = 'zero for want of a catalogue'
            else:
                row['cell_years_with_value'] = int(a.size)
        elif name in head.get('background', {}):
            meta = head['background'][name]
            a = np.fromfile(GRID / meta['file'], dtype=np.float32).reshape(n, len(meta['centuries']))
            row['from'] = meta['source']
            row['cell_centuries'] = int(a.size)
            row['cell_centuries_nonzero'] = int((a > 0).sum())
        else:
            src = d.get('default', {})
            row['from'] = 'rule ' + src.get('rule', '?')
            regions = [f.stem for f in sorted((H.LAYERS / 'regions').glob('*.yaml'))
                       if name in (H.load(f)['metadata'].get('description') or {})]
            if regions:
                row['overridden_by_regions'] = regions
        out['dimensions'][name] = row
    planned = [k for k, v in dims.items() if v.get('status') != 'active']
    out['planned'] = planned
    (ROOT / 'report_coverage.yaml').write_text(yaml.safe_dump(out, sort_keys=False, width=1000), encoding='utf-8')
    for k, v in out['dimensions'].items():
        print(k, v)
    print(f'{len(out["dimensions"])} active, {len(planned)} planned')


if __name__ == '__main__':
    main()
