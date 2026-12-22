"""Convenient entry point for the StepFlow graphical demo.

Usage:
    python run_stepflow.py
    python run_stepflow.py --no-camera
    python run_stepflow.py --workflow cook_instant_noodles
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ui.live_app import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
