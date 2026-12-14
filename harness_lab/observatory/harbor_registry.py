"""Register one prepared Harbor panel in an operator-owned local catalog."""

import argparse
import fcntl
import json
import os
import tempfile
import threading
from pathlib import Path

from harness_lab.observatory.harbor import HarborCatalog


def read_roots(registry):
    paths = json.loads(registry.read_bytes())
    if not isinstance(paths, list) or not all(
        isinstance(path, str) and Path(path).is_absolute() for path in paths
    ):
        raise ValueError("Expected a JSON array of absolute Harbor panel paths")
    return [Path(path) for path in paths]


def checked_catalog(roots, previous=()):
    catalog = HarborCatalog(roots)
    # Exercise the same summary projection the browser needs before publishing
    # a new root. Empty prepared panels are valid before the first attempt.
    for name, source in catalog.sources.items():
        if source.root.parent not in previous:
            try:
                source.run(name, details=False)
            except (AttributeError, KeyError, TypeError) as error:
                raise ValueError(
                    f"Unreadable Harbor configuration in {name}"
                ) from error
    return catalog


def register(registry, panel):
    """Serialize additions and expose only a complete, validated registry."""
    root = panel.resolve(strict=True)
    if registry.is_symlink():
        raise ValueError(
            "Choose a regular registry file in an operator-owned directory"
        )
    with registry.with_name(registry.name + ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            roots = read_roots(registry)
        except FileNotFoundError:
            roots = []
        updated = list(dict.fromkeys([*roots, root]))
        checked_catalog(updated, roots)
        if updated == roots:
            return
        with tempfile.NamedTemporaryFile(
            mode="w", dir=registry.parent, delete=False
        ) as temp:
            try:
                json.dump([str(p) for p in updated], temp, indent=2)
                temp.write("\n")
                temp.flush()
                os.replace(temp.name, registry)
            finally:
                Path(temp.name).unlink(missing_ok=True)


class RegisteredCatalog:
    """Use one consistent catalog per request. Retain the last valid set on error."""

    def __init__(self, registry):
        self.registry = registry
        self.lock = threading.Lock()
        self.roots = read_roots(registry)
        self.catalog = checked_catalog(self.roots)

    def current(self):
        with self.lock:
            try:
                roots = read_roots(self.registry)
                if roots != self.roots:
                    self.catalog = checked_catalog(roots, self.roots)
                    self.roots = roots
            except (OSError, ValueError) as error:
                return (
                    self.catalog,
                    f"Using previous Harbor panel list. Registration file error: {error}",
                )
            return self.catalog, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "registry", type=Path, help="JSON file in an existing trusted directory"
    )
    parser.add_argument(
        "panel", type=Path, help="selected experiment containing trials/"
    )
    args = parser.parse_args()
    try:
        register(args.registry, args.panel)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Cannot register Harbor panel: {error}\n")
    print(f"Registered {args.panel.resolve()} in {args.registry.resolve()}")


if __name__ == "__main__":
    main()
