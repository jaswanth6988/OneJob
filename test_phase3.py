"""Compatibility entry point for the isolated browser application checks."""
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    suite = Path(__file__).resolve().parent / "tests" / "test_application_browser.py"
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", str(suite)]))
