# History plugin

The tools of the world grid of the model library. The history layers are the LM files of `models/history/` in the model library: points, climate zones, strata templates, regions, timelines, institutions, real people and mechanisms (ADR 0178, ADR 0180). The grid is in `models_bin/grid/` of the library repository, with its catalogues `sources.yaml` and `dimensions.yaml`, its `calibration/` and `report_coverage.yaml`.

Every tool reads the layers through the loader of the engine and evaluates them with one step of the engine, `history_eval.py`, so a layer means the same in a tool, in a run of the engine and in a game. A step records the equations whose condition held, which tells which region set a value.

The plugin has no page in the GUI. The `lm_pack` plugin calls `export_point.py` for the cells a game names under `facts` in its `lm/deploy.yaml`.

## Commands

Run from the folder of the engine. The library is the one `models/` of the engine points to, or the folder in `LM_MODELS_DIR`.

```
python plugins/history/build_grid.py RAW_DIR [climate] [plague] [hyde]   build models_bin/grid from the raw sources
python plugins/history/export_point.py LON LAT FROM TO OUT.yaml          one cell and a span of years as an LM point model
python plugins/history/check_shock_years.py                              whether the grid sees the shocks recorded at the calibration points
python plugins/history/report_coverage.py                                what every active dimension rests on, cell by cell
```

`build_grid.py` needs the raw files named in `sources.yaml` and numpy, yaml and h5py; the other tools run on the grid kept in the library repository and need numpy and yaml.

## Files

| File | Holds |
|------|-------|
| `history_eval.py` | `load` merges a file over its imports with the loader of the engine; `Layers` loads some files into one model and evaluates them for a place and a year; `zone_of` finds the climate zone of a place |
| `export_point.py` | The cell nearest a place: background from its zone, HYDE and the regions, yearly inputs from the grid through the mechanisms, written as an LM point model in the form of `models/history/points`, LM format 1.1 (ADR 0181) |
| `build_grid.py`, `check_shock_years.py`, `report_coverage.py` | The grid, its calibration and its reports |
