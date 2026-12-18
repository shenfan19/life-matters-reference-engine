"""Build the grid of the history layers: the land cells, their background zone, and the dimensions from the sources.

Usage: python plugins/history/build_grid.py RAW_DIR [climate] [plague] [hyde]
RAW_DIR holds the raw files named in models_bin/grid/sources.yaml; they are read, never copied. With no part named, every
part whose raw files are present is built; a part not built keeps what grid.json already says of it. Needs numpy and
yaml; the climate part needs h5py.

Writes models_bin/grid/:
  cells.csv          one row per land cell: id, centre lon and lat, land share, zone of models/history/zones
  <dimension>.i8     yearly: one signed byte per cell and year, cells in the order of cells.csv, years in order
  <dimension>.f4     background: one float per cell and century, cells in order, then centuries in order
  grid.json          years, cells, and for each dimension its file, layout, scale, source, coverage and derivation
"""
import json
import sys
from pathlib import Path

import numpy as np
import yaml

import history_eval as H

GRID = H.GRID   # binary data of the library repository, read only by tools, with its catalogues
ROOT = GRID
YEARS = (100, 1900)          # the span of the game and of the defaults
STEP = 2.0                   # degrees, the grid of the reanalysis
MIN_LAND = 0.25              # a cell is land when at least this share of it is land
SOUTH_LIMIT = -60.0          # no settled land south of this
SAMPLES = 6                  # samples per side of a cell to measure its land share
SCALE = 0.05                 # standard deviations per byte step
YEARLY = {                   # dimension: (source id, file, variable)
    'dryness': ('lmr_v2_1', 'pdsi_MCruns_ensemble_mean_LMRv2.1.nc', 'pdsi'),
    'warmth': ('lmr_v2_1', 'air_MCruns_ensemble_mean_LMRv2.1.nc', 'air'),
}


def rings(geojson):
    for feat in geojson['features']:
        g = feat['geometry']
        polys = [g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']
        for poly in polys:
            yield np.asarray(poly[0], dtype=float)   # outer ring; holes in 110m land are negligible


def inside(px, py, ring):
    """Even-odd rule for many points against one ring."""
    x, y = ring[:, 0], ring[:, 1]
    res = np.zeros(px.shape, dtype=bool)
    j = len(ring) - 1
    for i in range(len(ring)):
        cond = ((y[i] > py) != (y[j] > py))
        with np.errstate(divide='ignore', invalid='ignore'):
            xcross = (x[j] - x[i]) * (py - y[i]) / (y[j] - y[i]) + x[i]
        res ^= cond & (px < xcross)
        j = i
    return res


def land_cells(geojson, lats, lons):
    lon180 = np.where(lons > 180, lons - 360, lons)
    LA, LO = np.meshgrid(lats, lon180, indexing='ij')
    off = (np.arange(SAMPLES) + 0.5) / SAMPLES * STEP - STEP / 2
    sy, sx = np.meshgrid(off, off, indexing='ij')
    px = (LO[..., None, None] + sx).ravel()
    py = (LA[..., None, None] + sy).ravel()
    hit = np.zeros(px.shape, dtype=bool)
    for ring in rings(geojson):
        x0, y0 = ring.min(axis=0)
        x1, y1 = ring.max(axis=0)
        m = (px >= x0) & (px <= x1) & (py >= y0) & (py <= y1)
        if m.any():
            hit[m] ^= inside(px[m], py[m], ring)
    share = hit.reshape(len(lats), len(lons), SAMPLES * SAMPLES).mean(axis=2)
    keep = (share >= MIN_LAND) & (LA >= SOUTH_LIMIT)
    return [(i, j, float(lon180[j]), float(lats[i]), float(share[i, j])) for i, j in zip(*np.nonzero(keep))]


def yearly(path, var, cells):
    import h5py
    with h5py.File(path, 'r') as f:
        t = f['time'][:]
        year0 = int(round(t[0] / 365.0))
        a, b = YEARS[0] - year0, YEARS[1] - year0 + 1
        ii = np.array([c[0] for c in cells])
        jj = np.array([c[1] for c in cells])
        out = np.empty((len(cells), b - a), dtype=np.float32)
        ds = f[var]
        for k in range(a, b, 100):
            block = ds[k:min(k + 100, b)].mean(axis=1)          # mean over the Monte Carlo runs
            out[:, k - a:k - a + block.shape[0]] = block[:, ii, jj].T
    mean = out.mean(axis=1, keepdims=True)
    std = out.std(axis=1, keepdims=True)
    std[std == 0] = 1
    z = (out - mean) / std
    return np.clip(np.round(z / SCALE), -127, 127).astype(np.int8)


def cell_index(cells):
    """Map a lon, lat to the nearest cell on the 2 degree grid, or None when that cell is not land."""
    at = {(round(c[3] / STEP), round(((c[2] + 180) % 360) / STEP)): n for n, c in enumerate(cells)}
    def find(lon, lat):
        return at.get((round(lat / STEP), round(((lon + 180) % 360) / STEP)))
    return find


def plague(path, cells):
    """Outbreaks per cell and year from the digitized Biraben inventory. In the file the column named Lat_WGS84
    holds the longitude and Lon_WGS84 the latitude; they are read by their values."""
    find = cell_index(cells)
    n_years = YEARS[1] - YEARS[0] + 1
    out = np.zeros((len(cells), n_years), dtype=np.int16)
    seen = set()
    with open(path, encoding='latin-1') as fh:
        next(fh)
        for line in fh:
            parts = line.rstrip('\n').rsplit(',', 5)
            if len(parts) != 6:
                continue
            _, _, _, year, lon, lat = parts
            y, lon, lat = int(year), float(lon), float(lat)
            n = find(lon, lat)
            if n is None or not (YEARS[0] <= y <= YEARS[1]):
                continue
            out[n, y - YEARS[0]] += 1
            seen.add(n)
    return np.clip(out, 0, 127).astype(np.int8), sorted(seen)


def read_cells():
    rows = (GRID / 'cells.csv').read_text(encoding='utf-8').splitlines()[1:]
    return [(None, None, float(r.split(',')[1]), float(r.split(',')[2]), float(r.split(',')[3])) for r in rows]


def hyde_block(path, cells):
    """Sum a HYDE 5 arc-minute ascii grid over each 2 degree cell."""
    with open(path, encoding='ascii') as fh:
        head = {}
        for _ in range(6):
            k, v = fh.readline().split()
            head[k.lower()] = float(v)
        a = np.loadtxt(fh, dtype=np.float64)
    nodata = head.get('nodata_value', -9999)
    a[a == nodata] = 0
    a[a < 0] = 0
    per = int(round(STEP / head['cellsize']))
    rows, cols = a.shape
    # rows run from north to south; build sums on 2 degree blocks aligned to the cell centres of the grid
    lat_top = head['yllcorner'] + rows * head['cellsize']
    out = np.zeros(len(cells))
    for n, c in enumerate(cells):
        lon, lat = c[2], c[3]
        r0 = int(round((lat_top - (lat + STEP / 2)) / head['cellsize']))
        c0 = int(round(((lon - STEP / 2) - head['xllcorner']) / head['cellsize']))
        r0c, r1c = max(r0, 0), min(r0 + per, rows)
        if c0 < 0:
            out[n] = a[r0c:r1c, c0 % cols:].sum() + a[r0c:r1c, :c0 + per].sum()
        elif c0 + per > cols:
            out[n] = a[r0c:r1c, c0:].sum() + a[r0c:r1c, :(c0 + per) - cols].sum()
        else:
            out[n] = a[r0c:r1c, c0:c0 + per].sum()
    return out


HYDE = {   # dimension: (file stem, unit)
    'population': ('popc_{t}.asc', 'people in the cell'),
    'urban_population': ('urbc_{t}.asc', 'people in towns in the cell'),
    'cropland': ('cropland{t}.asc', 'square kilometres'),
    'rice': ('tot_rice{t}.asc', 'square kilometres'),
    'grazing': ('grazing{t}.asc', 'square kilometres'),
}


def main(raw, parts):
    raw = Path(raw)
    sources = yaml.safe_load((ROOT / 'sources.yaml').read_text(encoding='utf-8'))['sources']
    head_path = GRID / 'grid.json'
    header = json.loads(head_path.read_text(encoding='utf-8')) if head_path.exists() else None
    want = set(parts) or {'climate', 'plague', 'hyde'}
    if 'climate' in want and (raw / YEARLY['dryness'][1]).exists():
        header = build_climate(raw, sources)
    if header is None:
        sys.exit('build the climate part first: it defines the cells')
    cells = read_cells()
    header.setdefault('background', {})
    if 'plague' in want and (raw / 'plague' / 'Historical_plague_outbreaks.txt').exists():
        q, seen = plague(raw / 'plague' / 'Historical_plague_outbreaks.txt', cells)
        q.tofile(GRID / 'plague.i8')
        lon = [cells[n][2] for n in seen]
        lat = [cells[n][3] for n in seen]
        header['yearly']['plague'] = {
            'file': 'plague.i8', 'dtype': 'int8', 'layout': 'cell-major, then year', 'scale': 1,
            'unit': 'plague outbreaks recorded in the cell in the year', 'source': 'biraben_plague_buntgen_2012',
            'coverage': {'cells_with_any_record': len(seen), 'lon': [min(lon), max(lon)], 'lat': [min(lat), max(lat)],
                         'note': 'Europe and the Mediterranean, 1347 to 1900; elsewhere and before 1347 the value is 0 because there is no catalogue, not because there was no plague'},
            'derived': 'each recorded outbreak counted in the cell of its town; latitude and longitude read from the swapped columns of the file',
        }
        print(f'plague: {int(q.sum())} outbreaks in {len(seen)} cells')
    hy = raw / 'hyde'
    if 'hyde' in want and hy.exists():
        cents = list(range(YEARS[0], YEARS[1] + 1, 100))
        for dim, (stem, unit) in HYDE.items():
            files = [hy / stem.format(t=f'{y}AD') for y in cents]
            if not all(f.exists() for f in files):
                print(f'hyde: {dim} skipped, files missing')
                continue
            arr = np.stack([hyde_block(f, cells) for f in files], axis=1).astype(np.float32)
            arr.tofile(GRID / f'{dim}.f4')
            header['background'][dim] = {
                'file': f'{dim}.f4', 'dtype': 'float32', 'layout': 'cell-major, then century', 'centuries': cents,
                'unit': unit, 'source': 'hyde_3_2_1', 'derived': 'sum of the 5 arc-minute grid over the cell',
            }
            print(f'hyde: {dim} written, {len(cents)} centuries')
    head_path.write_text(json.dumps(header, indent=2) + '\n', encoding='utf-8')


def build_climate(raw, sources):
    raw = Path(raw)
    sources = yaml.safe_load((ROOT / 'sources.yaml').read_text(encoding='utf-8'))['sources']
    land = json.loads((raw / 'ne_110m_land.geojson').read_text(encoding='utf-8'))
    with h5py.File(raw / YEARLY['dryness'][1], 'r') as f:
        lats, lons = f['lat'][:].astype(float), f['lon'][:].astype(float)
    cells = land_cells(land, lats, lons)
    GRID.mkdir(exist_ok=True)
    with open(GRID / 'cells.csv', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('cell,lon,lat,land_share,zone\n')
        for n, (_, _, lon, lat, share) in enumerate(cells):
            fh.write(f'{n},{lon:g},{lat:g},{share:.2f},{H.zone_of(lon, lat)}\n')
    header = {
        'format': 'history.grid/v1',
        'years': list(YEARS), 'cells': len(cells), 'cell_size_degrees': STEP,
        'cells_file': 'cells.csv', 'land': {'source': 'natural_earth_land_110m', 'min_share': MIN_LAND, 'south_limit': SOUTH_LIMIT},
        'yearly': {},
    }
    for dim, (src, fname, var) in YEARLY.items():
        if src not in sources:
            raise KeyError(f'source {src} is not in sources.yaml')
        q = yearly(raw / fname, var, cells)
        q.tofile(GRID / f'{dim}.i8')
        header['yearly'][dim] = {
            'file': f'{dim}.i8', 'dtype': 'int8', 'layout': 'cell-major, then year', 'scale': SCALE,
            'unit': 'standard deviations from the mean of the cell over the years of the grid',
            'source': src, 'source_file': fname, 'variable': var,
            'derived': 'mean over the Monte Carlo runs, then standardized per cell over the years of the grid',
        }
        print(f'{dim}: {q.shape[0]} cells x {q.shape[1]} years')
    print(f'{len(cells)} land cells written to {GRID}')
    return header


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
