"""Operator-selected host directories. Read once at startup, including in child processes."""

import os
from pathlib import Path

DEFAULT_LAB_ROOT = Path("/bulk/dlk/local-harness")
DEFAULT_MODELS_ROOT = Path("/bulk/dlk/big-local-models")


def configured_root(variable, default):
    value = Path(os.environ.get(variable) or default)
    if not value.is_absolute() or ".." in value.parts:
        raise ValueError(f"{variable} must be an absolute directory: {value}")
    root = value.resolve()
    if root in (Path("/"), DEFAULT_LAB_ROOT.parent):
        raise ValueError(f"{variable} must name a dedicated directory: {root}")
    return root


LAB_ROOT = configured_root("LOCAL_HARNESS_ROOT", DEFAULT_LAB_ROOT)
MODELS_ROOT = configured_root("BIG_MODELS_ROOT", DEFAULT_MODELS_ROOT)
RUNS_ROOT = LAB_ROOT / "runs"


def relocated_dependency(path):
    """Resolve a historical Lab-owned runtime input without changing its recorded digest."""
    if path.is_relative_to(DEFAULT_LAB_ROOT):
        return LAB_ROOT / path.relative_to(DEFAULT_LAB_ROOT)
    return path
