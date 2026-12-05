"""Root entry point for seeding the DistriMind database.

Delegates to ``backend/scripts/seed.py`` so there is a single implementation.

Usage::

    python scripts/seed_database.py            # fill missing demo data
    python scripts/seed_database.py --reset    # drop and recreate every table first
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
SEED = BACKEND / "scripts" / "seed.py"

if not SEED.exists():  # pragma: no cover - defensive
    raise SystemExit(f"Seeder not found at {SEED}")

sys.path.insert(0, str(BACKEND))
runpy.run_path(str(SEED), run_name="__main__")
