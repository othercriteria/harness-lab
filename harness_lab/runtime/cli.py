"""Argument definitions shared by the campaign and its child processes."""

import argparse
from functools import cache
from pathlib import Path

from harness_lab.runtime.protocol import profiles, protocols, tasks


class ListCatalog(argparse.Action):
    """Like --help, listing does not require launch arguments."""

    def __call__(self, parser, namespace, values, option_string=None):
        for name in self.const():
            print(name)
        parser.exit()


def add_selection(parser, argument, kind, catalog, **kwargs):
    # argparse's choices expands the whole catalog on a typo, even with a
    # metavar. Use one lazy lookup for both validation and discovery instead.
    listing = f"--list-{kind}s"

    def validate(value):
        if value not in catalog():
            raise argparse.ArgumentTypeError(
                f"unknown {kind} {value!r}. Use {listing} to see supported names."
            )
        return value

    parser.add_argument(argument, type=validate, metavar=kind.upper(), **kwargs)
    parser.add_argument(
        listing,
        action=ListCatalog,
        const=catalog,
        nargs=0,
        help=f"List {kind} names for this command and exit",
    )


def add_run_arguments(parser, *, allow_preview=True):
    parser.add_argument("--output", type=Path, required=True, metavar="DIR")
    if allow_preview:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print the launch command without running it. "
            "Set LOCAL_HARNESS_HOST_PROFILE to dedicated or skaia first.",
        )
    parser.add_argument("--seeds", nargs="+", type=int, default=[42], metavar="SEED")
    parser.add_argument(
        "--weight-verification", choices=("full", "metadata"), default="full"
    )


def add_pilot_arguments(parser, *, allow_preview=True):
    add_run_arguments(parser, allow_preview=allow_preview)
    add_selection(
        parser,
        "--profile",
        "profile",
        profiles,
        required=True,
        help="Model profile from the server registry",
    )
    add_selection(
        parser, "--tasks", "task", cache(tasks), nargs="+", default=["config-overlay"]
    )
    add_selection(parser, "--protocol", "protocol", protocols, default="mvp")
    warmup = parser.add_mutually_exclusive_group()
    warmup.add_argument("--prefix-warmup-request", type=Path, metavar="FILE")
    if allow_preview:  # The outer launcher passes a concrete file to serve_trial.
        warmup.add_argument(
            "--warm-current-prefix",
            action="store_true",
            help="Generate and warm the current public Worker prompt before scoring.",
        )
    parser.add_argument(
        "--split", choices=["development", "reserved"], default="development"
    )
