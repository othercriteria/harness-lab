"""Find the sibling package when a filename launch puts only scripts/ on sys.path."""

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

# Execute the actual package initializer with its ordinary name, origin and
# submodule search path. All subsequent imports use normal package discovery.
_init = Path(__file__).resolve().parents[1] / "harness_lab" / "__init__.py"
_spec = spec_from_file_location(__name__, _init)
if _spec is None or _spec.loader is None:
    raise ImportError(f"Cannot load the Harness Lab package at {_init}")
_package = module_from_spec(_spec)
sys.modules[__name__] = _package
_spec.loader.exec_module(_package)
