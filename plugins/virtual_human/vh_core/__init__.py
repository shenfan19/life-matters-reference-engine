"""vh_core — everything that knows what a virtual human is (ADR 0185).

Plain Python: no HTTP, no page. Three shells sit on it as siblings — the plugin's
endpoints, `backend.py` as a command line, and the tests — and none of them wraps
another. The body itself is never here; it is the component files of the model
library (ADR 0185 point 1).
"""
from . import assembly, presets, runs, simulate            # noqa: F401

__all__ = ['assembly', 'presets', 'runs', 'simulate']
