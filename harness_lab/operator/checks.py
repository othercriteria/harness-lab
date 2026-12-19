"""Shared options for local development checks."""

import argparse
import os


def positive_jobs(value: str) -> int:
    count = int(value)
    if count < 1:
        raise argparse.ArgumentTypeError("--jobs must be positive")
    return count


def add_jobs(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "-j",
        "--jobs",
        type=positive_jobs,
        default=min(8, os.process_cpu_count() or 1),
        help="Concurrent checks (default up to 8, use 1 for serial execution)",
    )
