"""Offline reading of fixed-artifact regrades and paired diagnostic samples."""

import hashlib
import json
import math
import re
from statistics import mean, median

EIGEN = "largest-eigenval"
MJCF = "tune-mjcf"
EXPECTED = {
    EIGEN: {
        f"test_{kind}[{size}]"
        for kind in ("eigen_pair", "dominance_eigenvalue", "speedup")
        for size in range(2, 11)
    },
    MJCF: {
        "test_model_ref_unchanged",
        "test_tuned_model_exists",
        "test_correctness",
        "test_model_speed",
    },
}
EIGEN_CASES = {"complex", "tie", "defective"}
for size in range(1, 11):
    EIGEN_CASES.update((f"zero-{size}", f"negative-{size}"))
    EIGEN_CASES.update(f"normal-{size}-{index}" for index in range(8))


def pytest_failures(task, transcript, status):
    """Do not turn infrastructure failures or collapsed parameter lists into losses."""
    cases = re.findall(
        r"^(PASSED|FAILED) \S*\btest_outputs\.py::(\S+)", transcript, re.M
    )
    failed = [name for result, name in cases if result == "FAILED"]
    if (
        len(cases) != len(EXPECTED[task])
        or {key for _, key in cases} != EXPECTED[task]
        or status != int(bool(failed))
    ):
        raise ValueError("Incomplete or inconsistent pytest result")
    return failed


def duration(value):
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise ValueError("Expected a finite positive duration")
    return value


def eigen_summary(data):
    cases = data["cases"]
    if set(cases) != EIGEN_CASES:
        raise ValueError("Incomplete eigenvalue checks")
    summary = {
        "incorrect": [
            name
            for name, v in cases.items()
            if v.get("pair") is not True or v.get("dominant") is not True
        ],
        "mutations": [name for name, v in cases.items() if v.get("unchanged") is False],
    }
    if "timing_error" in data:
        return dict(summary, timing_error=data["timing_error"])
    rows = data["timings_ns"]
    expected = [(size, batch) for size in range(2, 11) for batch in range(6)]
    if [(r["size"], r["batch"]) for r in rows] != expected:
        raise ValueError("Expected six ordered batches per size")
    ratios = {str(size): [] for size in range(2, 11)}
    for r in rows:
        order = ["reference", "candidate"]
        if r["batch"] % 2:
            order.reverse()
        if r["order"] != order:
            raise ValueError("Wrong batch order")
        for role in order:
            samples = r["samples_ns"][role]
            if len(samples) != 100 or median(map(duration, samples)) != r[role]:
                raise ValueError("Inconsistent batch median")
        ratios[str(r["size"])].append(
            duration(r["reference"]) / duration(r["candidate"])
        )
    return dict(
        summary,
        statistic="median of paired reference/candidate batch median ratios, higher is faster",
        by_size={
            size: {
                "median": median(values),
                "faster_batches": sum(v > 1 for v in values),
                "range": [min(values), max(values)],
            }
            for size, values in ratios.items()
        },
    )


def mjcf_summary(rows):
    if [r["seed"] for r in rows] != list(range(12)):
        raise ValueError("Expected twelve ordered perturbations")
    ratios = []
    for r in rows:
        order = ["candidate", "reference"]
        if r["seed"] % 2:
            order.reverse()
        if r["order"] != order:
            raise ValueError("Wrong simulation order")
        times = r["seconds"]
        ratios.append(duration(times["candidate"]) / duration(times["reference"]))
        if (
            type(r["grader"]) is not bool
            or type(r["max_abs"]) not in (int, float)
            or not math.isfinite(r["max_abs"])
            or r["max_abs"] < 0
        ):
            raise ValueError("Invalid state comparison")
    return {
        "statistic": "mean of paired candidate/reference times, lower is faster",
        "mean": mean(ratios),
        "range": [min(ratios), max(ratios)],
        "target": 0.6,
        "within_target": sum(r <= 0.6 for r in ratios),
        "allclose_failed_seeds": [r["seed"] for r in rows if not r["grader"]],
        "max_component_error": max(r["max_abs"] for r in rows),
    }


def measurement(task, row):
    if row["truncated"]:
        return {"incomplete": "output limit"}
    if row["exit"] is None:
        return {"incomplete": "timeout"}
    text = row["transcript"]
    try:
        if row["kind"] == "upstream":
            return {"failed": pytest_failures(task, text, row["exit"])}
        if row["exit"] != 0:
            return {"incomplete": f"diagnostic exit {row['exit']}"}
        if task == EIGEN:
            return eigen_summary(json.loads(text))
        return mjcf_summary([json.loads(line) for line in text.splitlines()])
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError) as error:
        return {"incomplete": str(error)}


def summarize(stream):
    lines = iter(stream)
    header = json.loads(next(lines, ""))
    task = header["task"]
    n = header["regrades_requested"]
    if task not in EXPECTED or type(n) is not int or not 0 <= n <= 20:
        raise ValueError("Invalid replay schedule")
    report = {"protocol": header, "upstream": []}
    for i, line in enumerate(lines):
        row = json.loads(line)
        if i > n or row["kind"] != ("upstream" if i else "paired"):
            raise ValueError("Unexpected replay order or count")
        if (
            hashlib.sha256(row["transcript"].encode()).hexdigest()
            != row["transcript_sha256"]
        ):
            raise ValueError("Transcript hash mismatch")
        item = measurement(task, row)
        item.update(
            limits=row["limits"],
            exit=row["exit"],
            transcript_sha256=row["transcript_sha256"],
        )
        if i:
            report["upstream"].append(item)
        else:
            report["paired"] = item
    if "paired" not in report or len(report["upstream"]) != n:
        raise ValueError("Receipt stopped before all scheduled runs were recorded")
    report["upstream_counts"] = {
        "passed": sum(row.get("failed") == [] for row in report["upstream"]),
        "failed": sum(bool(row.get("failed")) for row in report["upstream"]),
        "incomplete": sum("incomplete" in row for row in report["upstream"]),
    }
    return report
