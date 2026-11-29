"""Run the dependency-free mock interaction and workflow demo."""

from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app import create_demo_app  # noqa: E402


if __name__ == "__main__":
    create_demo_app().run()

