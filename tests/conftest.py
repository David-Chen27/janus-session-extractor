"""
conftest.py — pytest configuration for the test suite.

Adds the worktree root to sys.path so that ``import extractor`` works
regardless of how pytest is invoked (e.g. from the project root or from
inside the tests/ directory).
"""

import sys
from pathlib import Path

# Insert the project root (parent of this file's directory) at the front of
# sys.path so the ``extractor`` package is importable without installation.
_project_root = str(Path(__file__).parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)
