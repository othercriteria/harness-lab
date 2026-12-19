"""Run the Lab's unittest suites from the checkout root."""

import argparse
import io
import os
import sys
import time
import unittest
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing import get_context

from harness_lab.operator.checks import add_jobs


def run_group(group: unittest.TestSuite | unittest.TestCase) -> tuple[int, int, str]:
    """Keep unittest fixtures together and return failures with their tracebacks."""
    log = io.StringIO()
    result = unittest.TextTestRunner(stream=log, verbosity=0).run(group)
    return (
        result.testsRun,
        len(result.skipped),
        "" if result.wasSuccessful() else log.getvalue(),
    )


def run(suite: unittest.TestSuite, jobs: int) -> int:
    if not suite.countTestCases():
        print("No tests selected", file=sys.stderr)
        return 1
    # Discovery and tests.portable both produce one suite per module or
    # explicitly selected class. Never distribute individual methods.
    if jobs == 1:
        return int(not unittest.TextTestRunner(verbosity=0).run(suite).wasSuccessful())

    # Feed larger groups to the shared queue first to reduce the long tail.
    groups = sorted(suite, key=lambda group: group.countTestCases(), reverse=True)
    jobs = min(jobs, len(groups))
    started = time.monotonic()
    ran = skipped = 0
    failed = False
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        pending = [pool.submit(run_group, group) for group in groups]
        for future in as_completed(pending):
            count, omitted, failure = future.result()
            ran += count
            skipped += omitted
            if failure:
                print(failure, file=sys.stderr, end="")
                failed = True
    print(
        f"Ran {ran} tests in {time.monotonic() - started:.3f}s "
        f"({jobs} processes, {skipped} skipped)",
        file=sys.stderr,
    )
    print("FAILED" if failed else "OK", file=sys.stderr)
    return int(failed)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--full", action="store_true", help="Discover all workstation tests"
    )
    add_jobs(parser)
    args = parser.parse_args()
    if args.full and (
        os.getenv("MEMORY_SCOPE_LIVE_ROOT") or os.getenv("LAB_TEST_HOST_GUARD") == "1"
    ):
        print("Using serial execution for live host checks", file=sys.stderr)
        args.jobs = 1
    loader = unittest.TestLoader()
    suite = (
        loader.discover("tests")
        if args.full
        else loader.loadTestsFromName("tests.portable")
    )
    # Let unittest print import and discovery errors in their original process.
    try:
        return run(suite, 1 if loader.errors else args.jobs)
    except Exception as error:
        if args.jobs > 1:
            error.add_note("To diagnose a runner failure, repeat with -j 1.")
        raise


if __name__ == "__main__":
    sys.exit(main())
