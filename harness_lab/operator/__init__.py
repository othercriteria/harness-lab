"""Operator commands for a full Lab checkout."""

from pathlib import Path

# Keep the checkout root even if the package directory is a symlink.
PROJECT = Path(__file__).absolute().parents[2]
