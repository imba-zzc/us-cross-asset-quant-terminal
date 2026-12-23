"""Run the offline SDK smoke path with the installed interpreter, from any cwd."""

from pathlib import Path
import sys

import pytest

if __name__ == "__main__":
    sys.exit(pytest.main(["-q", "-s", str(Path(__file__).resolve().parent / "tests" / "test_stdio.py")]))
