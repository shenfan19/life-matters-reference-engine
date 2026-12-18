"""Export a cell of the grid and a span of years as an LM point model, in the form of models/history/points.

Usage: python plugins/history/export_point.py LON LAT FROM TO OUT.yaml

The yearly inputs come from the grid through the equations of every LM model in models/history/mechanisms/, evaluated
by the engine, so each formula lives in one place. A yearly dimension enters a mechanism under the input name
dimensions.yaml gives it. The households, stores and pathogen load come from the LM files of models/history: the zone
of the cell with its strata template, the refinement by HYDE in rules/background_from_hyde.yaml, and the regions,
evaluated by the engine at the centre of the cell (history_eval.py). Needs numpy and yaml.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
import yaml

import history_eval as H

GRID = H.GRID
ROOT = GRID     # the catalogues and the calibration are kept beside the grid
MECHS = H.LAYERS / 'mechanisms'
HYDE = H.LAYERS / 'rules' / 'background_from_hyde.yaml'
OUTPUTS = ('food_delta', 'fluid_delta', 'cold_level', 'epidemic_level')
FIELDS = ['share', 'food', 'wealth', 'activity', 'exposure']


def load_grid():
    head = json.loads((GRID / 'grid.json').read_text(encoding='utf-8'))
    with open(GRID / head['cells_file'], encoding='utf-8') as fh:
        cells = list(csv.DictReader(fh))
    n, y0, y1 = head['cells'], head['years'][0], head['years'][1]
    data = {}
    for dim, d in head['yearly'].items():
        a = np.fromfile(GRID / d['file'], dtype=np.int8).reshape(n, y1 - y0 + 1)
        data[dim] = (a, d['scale'])
    # background dimensions are read by tools that need them; see background()
    return head, cells, data


_layers = {}


def layers_of(paths, extra=None):
    """The layers of some files loaded once into the engine."""
    key = tuple(map(str, paths))
    if key not in _layers:
        _layers[key] = H.Layers(paths, extra)
    return _layers[key]


def background(head, cell, year, zone_doc):
    """The background of a cell in the century of a year: the zone file, refined by HYDE where the grid has it, then the
    regions, all evaluated by the engine at the centre of the cell."""
    lonlat = (float(cell['lon']), float(cell['lat']))
    zone_label = zone_doc['metadata']['description']['staple']
    zone_file = H.LAYERS / 'zones' / f'zone_{cell["zone"]}.yaml'
    files, given = [zone_file], {}
    out = {'evidence': 'assumption', 'source': f'models/history/zones/{zone_doc["metadata"]["name"]}.yaml'}
    bg = head.get('background') or {}
    hyde = None
    if {'population', 'urban_population', 'cropland', 'rice', 'grazing'} <= set(bg):
        cents = bg['population']['centuries']
        k = max(i for i, c in enumerate(cents) if c <= max(year, cents[0]))
        n, ci = head['cells'], int(cell['cell'])
        val = {d: float(np.fromfile(GRID / bg[d]['file'], dtype=np.float32).reshape(n, len(cents))[ci, k]) for d in bg}
        lat, share = float(cell['lat']), float(cell['land_share'])
        area = (111.32 * 2) ** 2 * np.cos(np.radians(lat)) * share
        hyde = {
            'density': float(val['population'] / area) if area > 0 else 0.0,
            'urban_share': val['urban_population'] / val['population'] if val['population'] > 0 else 0.0,
            'rice_share': val['rice'] / val['cropland'] if val['cropland'] > 0 else 0.0,
            'grazing_share': val['grazing'] / (val['cropland'] + val['grazing']) if val['cropland'] + val['grazing'] > 0 else 0.0,
            'people': val['population'], 'century': cents[k],
        }
        hdoc = H.load(HYDE)
        files.append(HYDE)
        given = {k2: hyde[k2] for k2 in ('density', 'urban_share', 'rice_share', 'grazing_share', 'people')}
    regions = sorted((H.LAYERS / 'regions').glob('*.yaml'))
    env, ran = layers_of(files + regions).at(lonlat, year, given)
    label = zone_label
    if hyde is not None:
        p = env
        kind = 'rice' if hyde['rice_share'] >= p['rice_share_for_rice'] else 'herding' if hyde['grazing_share'] >= p['grazing_share_for_herding'] else 'grain'
        label = hdoc['metadata']['description']['staple_classes'][kind]
    hit = [f'regions/{f.stem}' for f in ran if f in regions]
    for f in ran:
        if f in regions:
            label = H.load(f)['metadata']['description']['staple']
    out = {'pathogen_load': float(round(env['pathogen_exposure'], 3)) if hyde is not None else env['pathogen_exposure'],
           'storage': env['storage'], 'staple': label, **out}
    if hyde is not None:
        out.update({'density': round(hyde['density'], 2), 'urban_share': round(hyde['urban_share'], 3), 'rice_share': round(hyde['rice_share'], 3),
                    'grazing_share': round(hyde['grazing_share'], 3), 'people': int(round(hyde['people'])), 'century': hyde['century'],
                    'evidence': 'estimate', 'source': f'hyde_3_2_1, century {hyde["century"]}, with models/history/rules/background_from_hyde.yaml'})
        out['settled'] = bool(env['settled'])
    if hit:
        out['regions'] = hit
    return out


def nearest(cells, lon, lat):
    def dist(c):
        dl = (float(c['lon']) - lon + 180) % 360 - 180
        return dl * dl + (float(c['lat']) - lat) ** 2
    return min(cells, key=dist)


def mechanism():
    """The mechanisms of models/history/mechanisms loaded into the engine. Two mechanisms may share a parameter only with
    the same value and may not compute the same variable."""
    files = sorted(MECHS.glob('*.yaml'))
    params, computed = {}, {}
    for f in files:
        m = H.load(f)
        for k, v in m['variables'].items():
            if v['type'] == 'parameter':
                if k in params and params[k] != v['value']:
                    raise ValueError(f'{f.name}: parameter {k} differs from another mechanism')
                params[k] = v['value']
        for e in m['equations'].values():
            for k in e['dynamics']:
                if k in computed:
                    raise ValueError(f'{f.name}: {k} is computed by two mechanisms')
                computed[k] = f
    return layers_of(files)


def inputs_of():
    d = yaml.safe_load((ROOT / 'dimensions.yaml').read_text(encoding='utf-8'))['dimensions']
    return {k: v['input'] for k, v in d.items() if v.get('status') == 'active' and 'input' in v}


def year_inputs(mech, lonlat, year, values, storage):
    env, _ = mech.at(lonlat, year, dict(values, storage=storage))
    return {k: round(float(env[k]), 3) if k in env else 0.0 for k in OUTPUTS}


def main(lon, lat, y_from, y_to, out):
    head, cells, data = load_grid()
    if not (head['years'][0] <= y_from <= y_to <= head['years'][1]):
        sys.exit(f'years must be within {head["years"]}')
    cell = nearest(cells, lon, lat)
    ci = int(cell['cell'])
    zone_doc = H.load(H.LAYERS / 'zones' / f'zone_{cell["zone"]}.yaml')
    zdesc = zone_doc['metadata']['description']
    tref = f'models/history/rules/{zdesc["template"]}.yaml'
    tvals = H.values(zone_doc)
    mech = mechanism()
    lonlat = (float(cell['lon']), float(cell['lat']))
    names = inputs_of()
    back = background(head, cell, y_from, zone_doc)
    pid = f'grid_{ci}_{y_from}'
    rows, shock_years = {k: [] for k in OUTPUTS}, []
    for y in range(y_from, y_to + 1):
        k = y - head['years'][0]
        vals = {names[dim]: float(a[ci, k]) * sc for dim, (a, sc) in data.items() if dim in names}
        v = year_inputs(mech, lonlat, y, vals, back['storage'])
        if not any(v.values()):
            continue
        shock_years.append(y)
        told = ', '.join(f'{dim} {float(a[ci, k]) * sc:+.2f}' for dim, (a, sc) in data.items() if dim in names)
        srcs = ', '.join(sorted({head['yearly'][dim]['source'] for dim in data if dim in names}))
        ref = (f'Grid cell {ci} at {cell["lon"]}, {cell["lat"]}, year {y}: {told}; sources {srcs}; through the mechanisms of '
               f'models/history/mechanisms with stores {back["storage"]}.')
        for var in OUTPUTS:
            rows[var].append({'year': y, var: v[var], 'evidence_level': 'estimate', 'reference': ref})
    strata = H.load(H.LAYERS / 'rules' / f'{zdesc["template"]}.yaml')['metadata']['description']['strata']
    variables = {
        'first_year': {'type': 'parameter', 'value': y_from, 'unit': 'year', 'description': 'First year of the point'},
        'last_year': {'type': 'parameter', 'value': y_to, 'unit': 'year', 'description': 'Last year of the point'},
    }
    if shock_years:
        variables['shock_first'] = {'type': 'parameter', 'value': shock_years[0], 'unit': 'year', 'description': 'First year of a reconstructed shock'}
        variables['shock_last'] = {'type': 'parameter', 'value': shock_years[-1], 'unit': 'year', 'description': 'Last year of a reconstructed shock'}
    variables.update({
        'recorded': {'type': 'input', 'value': 1, 'unit': 'dimensionless', 'bounds': [0, 1],
                     'description': '1 for the years as reconstructed, 0 for the same years without the reconstructed changes'},
        'food_delta': {'type': 'state', 'value': 0.0, 'unit': 'yearly need', 'bounds': [-1, 1], 'description': 'Change of food from an ordinary year'},
        'fluid_delta': {'type': 'state', 'value': 0.0, 'unit': 'yearly need', 'bounds': [-1, 1], 'description': 'Change of clean water from an ordinary year'},
        'cold_level': {'type': 'state', 'value': 0.0, 'unit': 'dimensionless', 'bounds': [0, 1], 'description': 'Extra cold of the year'},
        'epidemic_level': {'type': 'state', 'value': 0.0, 'unit': 'dimensionless', 'bounds': [0, 1], 'description': 'Epidemic of the year'},
        'pathogen_exposure': {'type': 'parameter', 'value': back['pathogen_load'], 'unit': 'dimensionless', 'bounds': [0, 1],
                              'description': 'Exposure to pathogens in an ordinary year', 'evidence_level': back['evidence'],
                              'reference': back['source']},
        'marriage_age_female': {'type': 'parameter', 'value': tvals['marriage_age_female'], 'unit': 'year', 'bounds': [10, 40],
                                'description': 'Usual age at first marriage, women', 'evidence_level': 'assumption', 'reference': tref},
        'marriage_age_male': {'type': 'parameter', 'value': tvals['marriage_age_male'], 'unit': 'year', 'bounds': [10, 40],
                              'description': 'Usual age at first marriage, men', 'evidence_level': 'assumption', 'reference': tref},
    })
    for s in strata:
        for f in FIELDS:
            variables[f'{f}_{s}'] = {'type': 'parameter', 'value': tvals[f'{f}_{s}'], 'unit': 'yearly need' if f == 'food' else 'dimensionless',
                                     'bounds': [0, 2] if f == 'food' else [0, 1], 'description': f'{f} of {s} households',
                                     'evidence_level': 'assumption', 'reference': tref}
    equations = {'ordinary_year': {'description': 'Each step starts from an ordinary year; the reconstructed years overwrite it.',
                                   'priority': 11, 'dynamics': {k: '0' for k in OUTPUTS}}}
    if shock_years:
        for var in OUTPUTS:
            equations[f'recorded_{var}'] = {'description': f'{var} of the reconstructed years, from the grid through the mechanisms.',
                                            'condition': 'recorded == 1', 'priority': 10,
                                            'rows': {'key': 'year', 'fill': 'none', 'data': rows[var]}}
    for s in strata:
        variables[f'usable_food_{s}'] = {'type': 'state', 'value': 0.0, 'unit': 'yearly need', 'bounds': [0, 3],
                                         'description': f'Food a person of a {s} household has in the year'}
        equations[f'usable_food_{s}'] = {'description': 'The food of an ordinary year plus the change of the year, scaled by exposure',
                                         'dynamics': {f'usable_food_{s}': f'max(0, food_{s} + food_delta * exposure_{s})'}}
    model = {
        'metadata': {
            'name': pid, 'version': '1', 'lm_format_version': '1.1', 'updated': '2026-12-17',
            'reviewed': 'false - Generated by plugins/history/export_point.py of the LM Reference Engine, not reviewed.',
            'description': {
                'problem': f'The surroundings of grid cell {ci} from {y_from} to {y_to}, generated from the history grid by rule.',
                'result': 'Yearly food, water and cold from a climate reanalysis through one mechanism, households from the zone template.',
                'limitations': 'Every value is an estimate or an assumption of the first phase, not yet calibrated; no epidemics, markets or relief yet.',
                'place': f'grid cell {ci}, centre {cell["lon"]}, {cell["lat"]}',
                'strata': strata,
                'strata_source': {'evidence_level': 'assumption', 'reference': tref},
                'grid_background': {k: (bool(v) if isinstance(v, (bool, np.bool_)) else float(v) if isinstance(v, (np.floating,)) else v) for k, v in back.items()},
            },
            'tags': ['history', 'grid', 'generated'],
            'status': 'draft', 'visibility': 'dev',
        },
        'variables': variables,
        'equations': equations,
        'simulation': {
            'step_size': {'value': 1, 'unit': 'day'}, 'start_date': f'{y_from:04d}-01-01', 'end_date': f'{y_to:04d}-12-31',
            'output_variables': [f'usable_food_{s}' for s in strata],
            'plans': [{'id': 'history', 'label': 'The years as reconstructed', 'regimens': []},
                      {'id': 'no_shock', 'label': 'The same years without the reconstructed shocks',
                       'regimens': [{'variable': 'recorded', 'value': 0, 'delivery': 'level'}]}],
        },
    }
    Path(out).write_text(yaml.safe_dump(model, sort_keys=False, allow_unicode=True, width=1000), encoding='utf-8')
    print(f'cell {ci} ({cell["lon"]}, {cell["lat"]}, {cell["zone"]}): {len(shock_years)} shock years {shock_years[:12]} -> {out}')
    print('  background:', {k: back[k] for k in back if k not in ('source',)})


if __name__ == '__main__':
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    main(float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
