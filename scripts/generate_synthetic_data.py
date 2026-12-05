"""Root entry point for generating synthetic DistriMind data.

The generator is the same idempotent seeder used by ``seed_database.py``; it
creates a deterministic synthetic world based on ``SEED_*`` settings.

Usage::

    python scripts/generate_synthetic_data.py
    python scripts/generate_synthetic_data.py --reset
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
