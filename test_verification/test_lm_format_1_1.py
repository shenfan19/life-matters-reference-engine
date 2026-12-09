"""LM format 1.1 (ADR 0178): the year of a step, an array-valued place, in_box and near, table equations inline and
from models_csv, and imports from the library root with /. See models/test_fixtures/valid/test_valid_lm11_time_place.yaml."""

import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cli.runner import _time_hours  # noqa: E402
from reference_engine.src.model_structure.place_time import calendar_year, in_box, near  # noqa: E402
from reference_engine.src.reference_engine import ReferenceEngine  # noqa: E402

MODEL = 'test_fixtures/valid/test_valid_lm11_time_place'


def _rows(tmp_path):
    engine = ReferenceEngine(models_directory=str(ROOT / 'models'))
    assert engine.load_models([MODEL]), engine.loader.last_error
    out = tmp_path / 'lm11.csv'
    result = engine.run_simulation(None, _time_hours(engine), output_path=str(out))
    assert result['success'], result.get('error')
    with open(out, newline='', encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh))
    by_year = {}
    for r in rows:
        by_year.setdefault(int(float(r['year_seen'])), r)   # the first step of each year
    return by_year


def test_functions():
    assert in_box([-8.6, 53.6], [[-11, 2], [49, 61]]) == 1
    assert in_box([10, 53.6], [[-11, 2], [49, 61]]) == 0
    assert near([179.5, 0], [-179.5, 0], 1.5) == 1      # the short way round
    assert near([0, 0], [2, 0], 1.0) == 0
    assert calendar_year('1844-01-01', 0) == 1844
    assert calendar_year('1844-01-01', 366 * 86400) == 1845
    assert calendar_year('-0200-01-01', 400 * 86400) == -199


def test_year_place_and_tables(tmp_path):
    y = _rows(tmp_path)
    assert sorted(y)[0] == 1844 and sorted(y)[-1] == 1851
    # place: Ireland until 1850, then London, still in the isles
    assert float(y[1849]['in_ireland']) == 1 and float(y[1850]['in_ireland']) == 0
    assert float(y[1850]['in_isles']) == 1
    # inline table, fill none, over a base equation imported with /
    assert float(y[1844]['food_supply']) == pytest.approx(1.0)
    assert float(y[1845]['food_supply']) == pytest.approx(0.85)
    assert float(y[1846]['food_supply']) == pytest.approx(0.55)
    assert float(y[1847]['food_supply']) == pytest.approx(1.0)
    # CSV table, fill hold
    assert float(y[1846]['epidemic_level']) == pytest.approx(0.0)
    assert float(y[1847]['epidemic_level']) == pytest.approx(0.7)
    assert float(y[1848]['epidemic_level']) == pytest.approx(0.7)
    assert float(y[1849]['epidemic_level']) == pytest.approx(0.4)
    assert float(y[1851]['epidemic_level']) == pytest.approx(0.4)


def test_layers_of_data_past(tmp_path):
    engine = ReferenceEngine(models_directory=str(ROOT / 'models'))
    assert engine.load_models(['test_fixtures/valid/test_valid_lm11_layers']), engine.loader.last_error
    out = tmp_path / 'layers.csv'
    result = engine.run_simulation(None, _time_hours(engine), output_path=str(out))
    assert result['success'], result.get('error')
    with open(out, newline='', encoding='utf-8') as fh:
        y = {}
        for r in csv.DictReader(fh):
            y.setdefault(int(float(r['year_seen'])), r)
    # the region of south China overrides the stores of the subtropical zone
    assert float(y[1050]['storage']) == pytest.approx(0.3)
    assert float(y[1050]['pathogen_exposure']) == pytest.approx(0.45)
    # Champa rice: introduced in Jiangnan from 1011, common on farms of the lower Yangtze from 1127
    assert float(y[1010]['champa_rice_stage']) == 0
    assert float(y[1011]['champa_rice_stage']) == 1
    assert float(y[1127]['champa_rice_stage']) == 2
