"""Shared filesystem layout — single source of truth for both the GUI backend
(api_server.py via app_state.py) and the CLI (cli/main.py, batch.py).

Reads an optional `.env` file at the project root (see `.env.example`), then
falls back to OS environment variables, then to the defaults below.
"""

import os
import sys
from pathlib import Path

CURRENT_FILE = Path(__file__).resolve()
SRC_DIR = CURRENT_FILE.parent
BACKEND_DIR = SRC_DIR.parent


def _detect_project_root() -> Path:
    """__file__-based resolution breaks once the CLI ships as a PyInstaller exe
    (cli/build.spec): reference_engine/src is bundled inside the exe, so
    BACKEND_DIR.parent no longer points at the directory the user actually
    deployed (docs/cli.md: ship models/ — and now .env — alongside the exe).
    Mirrors the same sys.frozen check cli/main.py and batch.py already do.
    """
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return BACKEND_DIR.parent


PROJECT_ROOT = _detect_project_root()

try:
    from dotenv import load_dotenv
    # .env.local is the machine's own settings and is not tracked; it is read first, so its values win over .env
    load_dotenv(PROJECT_ROOT / '.env.local')
    load_dotenv(PROJECT_ROOT / '.env')
except ImportError:
    pass

if __package__:
    from .libraries import parse_extra_libraries, check_mounts
else:
    from libraries import parse_extra_libraries, check_mounts

def _resolve_env_path(env_var: str, default: Path) -> Path:
    """A relative value must resolve against PROJECT_ROOT, not the process's
    cwd — the GUI backend (cwd = reference_engine/) and the CLI (cwd = wherever
    invoked) would otherwise resolve the same .env value to different places.
    """
    raw = os.getenv(env_var)
    return (PROJECT_ROOT / raw) if raw else default


MODELS_DIR = _resolve_env_path("LM_MODELS_PATH", PROJECT_ROOT / "models")
# Extra model libraries mounted beside the primary one (ADR 0183), e.g. LM_MODELS_EXTRA=draft=D:/my-models/models
EXTRA_LIBRARIES = parse_extra_libraries(os.getenv("LM_MODELS_EXTRA"), PROJECT_ROOT)
if MODELS_DIR.exists():
    check_mounts(str(MODELS_DIR), EXTRA_LIBRARIES)
OUTPUT_DIR = _resolve_env_path("LM_OUTPUT_PATH", PROJECT_ROOT / "output")
SCS_MODE = os.getenv("SCS_MODE", "false").lower() == "true"

# A P1/P2 resource protection for public deployment (2026-06-25_task_prelaunch-publish-verification-checklist.md §4):
# a global concurrency cap, preventing multiple users from running large-scale optimizations/
# simulations at once and exhausting the server. The (N+1)th request returns 503, letting the
# frontend show "the server is busy, please retry later" instead of silently queuing or
# overloading the machine.
MAX_CONCURRENT_OPTS = int(os.getenv("LM_MAX_CONCURRENT_OPTS", "2"))
MAX_CONCURRENT_SIMS = int(os.getenv("LM_MAX_CONCURRENT_SIMS", "5"))

# In SCS mode, the runs one browser window may have going at once across its projects (ADR 0177): a project runs one
# job at a time, and a window with several projects open is held to this many, of which so many optimizations. The
# GUI reads them from /api/config and keeps the run buttons of the other projects off; the global caps above still
# hold for every client.
MAX_JOBS_PER_BROWSER = int(os.getenv("LM_MAX_JOBS_PER_BROWSER", "2"))
MAX_OPTS_PER_BROWSER = int(os.getenv("LM_MAX_OPTS_PER_BROWSER", "1"))

# The deployment environment's public-facing address (an IP or domain), added to the CORS
# allow_origins whitelist. Comma-separated, multiple values allowed. Not hardcoded in
# api_server.py, since that source file is shared by local development and anyone's own
# self-deployment and shouldn't be welded to one specific server's address; a value specific to
# this machine is written here instead (.env), not in the source code.
EXTRA_CORS_ORIGINS = [o.strip() for o in os.getenv("LM_EXTRA_CORS_ORIGINS", "").split(",") if o.strip()]

