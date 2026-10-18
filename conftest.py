"""Make src/, scripts/ and tests/ importable for pytest and unittest alike."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
for name in ("src", "scripts", "tests"):
    path = str(ROOT / name)
    if path not in sys.path:
        sys.path.insert(0, path)
