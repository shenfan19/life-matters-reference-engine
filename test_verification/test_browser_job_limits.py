"""Regression test for the limits of one browser window on the online demo (ADR 0177): GET /api/config gives the
runs a window may have going at once and how many of them may be optimizations, from LM_MAX_JOBS_PER_BROWSER and
LM_MAX_OPTS_PER_BROWSER."""

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from reference_engine.src.reference_engine import ReferenceEngine  # noqa: E402,F401
# See test_plugin_framework.py for why reference_engine/src goes in after the package import.
sys.path.insert(0, str(ROOT / 'reference_engine' / 'src'))
sys.path.insert(0, str(ROOT / 'reference_engine'))
import app_state  # noqa: E402
from routes import files as files_routes  # noqa: E402


def test_config_gives_the_limits_of_a_window(monkeypatch):
    monkeypatch.setattr(app_state, 'MAX_JOBS_PER_BROWSER', 3)
    monkeypatch.setattr(app_state, 'MAX_OPTS_PER_BROWSER', 1)
    app = FastAPI()
    app.include_router(files_routes.router)
    d = TestClient(app).get('/api/config').json()
    assert d['browser_jobs'] == {'total': 3, 'optimization': 1}
    assert 'scs_mode' in d

