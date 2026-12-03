"""Legacy filename callers import this name with only scripts/ on the import path."""

import sys
from pathlib import Path

_root = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, _root)
try:
    from harness_lab import bounded_diff as _implementation
finally:
    sys.path.remove(_root)

# One module identity also preserves changes to its diff limits via either name.
sys.modules[__name__] = _implementation
