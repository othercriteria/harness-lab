"""Filename entry point for the Lab operator commands."""

import sys

if __name__ == "__main__":
    try:
        from harness_lab.operator.cli import main

        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as error:
        print(f"lab: {error}", file=sys.stderr)
        raise SystemExit(1) from error
