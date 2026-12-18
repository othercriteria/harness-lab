"""Controls and diagnostics for bn-fit-modify. Run the real sample only inside the verifier."""

import base64
import csv
import hashlib
import io
import json
import math
import random
import statistics
import subprocess
import sys
from pathlib import Path

LEARNED = "learned_dag.csv"
INTERVENED = "intervened_dag.csv"
SAMPLE = "final_bn_sample.csv"
FILES = (LEARNED, INTERVENED, SAMPLE)
CASES = ("unchanged", "wrong-y", "constant-d", "shuffle-d")
COLUMNS = {"U", "Y", "R", "D", "M"}
INPUT = "bn_sample_10k.csv"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def table(data, columns):
    reader = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True)
    header = next(reader, [])
    rows = list(reader)
    if len(header) != len(columns) or set(header) != columns:
        raise ValueError("Unexpected or ambiguous CSV columns")
    if not rows or any(len(row) != len(header) for row in rows):
        raise ValueError("Empty or ragged CSV")
    return header, rows


def mutate(data, case):
    if case == "unchanged":
        return data
    if case not in CASES:
        raise ValueError("Unknown control")
    header, rows = table(data, COLUMNS)
    index = header.index("Y" if case == "wrong-y" else "D")
    values = [row[index] for row in rows]
    if case == "shuffle-d":
        random.Random(360).shuffle(values)
    else:
        values = ["1.0" if case == "wrong-y" else "0.0"] * len(rows)
    for row, value in zip(rows, values, strict=True):
        row[index] = value
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(header)
    writer.writerows(rows)
    return stream.getvalue().encode()


def check_mutation(original, replayed, case):
    if case == "unchanged":
        if original != replayed:
            raise ValueError("Unchanged control differs")
        return 0
    columns, before = table(original, COLUMNS)
    header, after = table(replayed, COLUMNS)
    if columns != header or len(before) != len(after):
        raise ValueError("Mutation changed sample shape")
    target = "Y" if case == "wrong-y" else "D"
    changed = 0
    for i, name in enumerate(columns):
        a, b = [row[i] for row in before], [row[i] for row in after]
        if name != target:
            if a != b:
                raise ValueError(f"Mutation also changed {name}")
            continue
        if case == "shuffle-d":
            if sorted(a) != sorted(b) or a == b:
                raise ValueError("Expected a nontrivial permutation of D")
        elif any(float(x) != (1 if target == "Y" else 0) for x in b):
            raise ValueError(f"Failed to replace {target}")
        changed = sum(x != y for x, y in zip(a, b, strict=True))
    return changed


def graph(data):
    header, rows = table(data, {"from", "to"})
    edges = sorted((r[header.index("from")], r[header.index("to")]) for r in rows)
    if len(edges) > 20 or any(a not in COLUMNS or b not in COLUMNS for a, b in edges):
        raise ValueError("Unexpected graph nodes or edge count")
    return {"columns": header, "edges": edges}


def sample_stats(data):
    names, rows = table(data, COLUMNS)
    numbers = [tuple(map(float, row)) for row in rows]
    finite = all(math.isfinite(x) for row in numbers for x in row)
    result = dict(
        columns=names, rows=len(rows), finite=finite, distinct=len(set(numbers))
    )
    for name in ("Y", "D"):
        values = [row[names.index(name)] for row in numbers]
        if all(map(math.isfinite, values)) and len(values) > 1:
            result[name] = dict(
                mean=statistics.fmean(values), variance=statistics.variance(values)
            )
        else:
            result[name] = {"unavailable": "nonfinite or insufficient observations"}
    # A direct measure of the relationship lost by shuffling D.
    u, d = ([row[names.index(name)] for row in numbers] for name in ("U", "D"))
    if finite and len(set(u)) > 1 and len(set(d)) > 1:
        result["correlation_U_D"] = statistics.correlation(u, d)
    else:
        result["correlation_U_D"] = {"unavailable": "constant or nonfinite data"}
    return result


def residuals(original, sample, edges):
    """Assume linear Gaussian mechanisms for the non-intervened nodes."""
    import numpy as np

    def columns(data):
        names, rows = table(data, COLUMNS)
        return dict(zip(names, np.asarray(rows, dtype=float).T, strict=True))

    x, y = columns(original), columns(sample)
    errors = []
    for node in sorted(COLUMNS - {"Y"}):
        parents = [a for a, b in edges if b == node]

        def design(frame):
            return np.column_stack(
                [np.ones(len(frame[node])), *(frame[p] for p in parents)]
            )

        a = design(x)
        coef, _, rank, _ = np.linalg.lstsq(a, x[node], rcond=None)
        scale = np.std(x[node] - a @ coef, ddof=a.shape[1])
        if rank != a.shape[1] or not scale > 0:
            return {"unavailable": "degenerate fit"}
        errors.append((y[node] - design(y) @ coef) / scale)
    z = np.column_stack(errors)
    return {
        "max_abs_standardized_residual_mean": float(abs(z.mean(axis=0)).max()),
        "max_abs_residual_covariance_deviation": float(
            abs(np.cov(z.T) - np.eye(len(errors))).max()
        ),
    }


def diagnose(original, files):
    result = {}
    for key, fn in ((LEARNED, graph), (INTERVENED, graph), (SAMPLE, sample_stats)):
        try:
            result[key] = fn(files[key])
        except (ValueError, OverflowError, csv.Error) as error:
            result[key] = {"unavailable": str(error)[:120]}
    learned = result[LEARNED].get("edges", [])
    intervened = result[INTERVENED].get("edges", [])
    stats = result[SAMPLE]
    if not stats.get("finite") or stats["rows"] < 2:
        fit = {"unavailable": "nonfinite or insufficient sample"}
    elif (
        len(learned) != 6
        or len(set(learned)) != 6
        or intervened != [e for e in learned if e[1] != "Y"]
    ):
        fit = {"unavailable": "missing or inconsistent graph evidence"}
    else:
        try:
            fit = residuals(original, files[SAMPLE], intervened)
            if any(isinstance(v, float) and not math.isfinite(v) for v in fit.values()):
                fit = {"unavailable": "nonfinite diagnostic"}
        except (ArithmeticError, ValueError, ImportError) as error:
            fit = {"unavailable": type(error).__name__}
    result["linear_gaussian_diagnostic"] = fit
    return result


def verifier_result(directory):
    reward = int((directory / "reward.txt").read_text().strip())
    results = json.loads((directory / "ctrf.json").read_bytes())["results"]
    tests = results["tests"]
    failed = sorted(t["name"] for t in tests if t["status"] == "failed")
    if (
        len(tests) != 9
        or len({t["name"] for t in tests}) != 9
        or any(t["status"] not in ("passed", "failed") for t in tests)
        or reward != int(not failed)
    ):
        raise ValueError("Incomplete or inconsistent verifier result")
    return {"reward": reward, "passed": len(tests) - len(failed), "failed": failed}


def main():
    if not Path("/.dockerenv").exists() or Path.cwd() != Path("/app"):
        raise RuntimeError("Run via replay_bn in a fresh verifier")
    request = json.load(sys.stdin)
    for path, expected in request["pins"].items():
        if sha(Path(path).read_bytes()) != expected:
            raise ValueError(f"Verifier input changed: {path}")
    case = request["case"]
    files = {
        name: base64.b64decode(request["files"][name], validate=True) for name in FILES
    }
    for name, data in files.items():
        with Path(name).open("xb") as stream:
            stream.write(mutate(data, case) if name == SAMPLE else data)
    transferred = {name: Path(name).read_bytes() for name in FILES}
    changed = check_mutation(files[SAMPLE], transferred[SAMPLE], case)
    if any(files[name] != transferred[name] for name in (LEARNED, INTERVENED)):
        raise ValueError("Graph changed")
    logs = Path("/logs/verifier")
    logs.mkdir(parents=True)
    subprocess.run(
        ["/bin/bash", "/tests/test.sh"], stdout=subprocess.DEVNULL, check=True
    )
    result = verifier_result(logs)
    result["changed_csv_fields"] = changed
    result["sha256"] = {name: sha(data) for name, data in transferred.items()}
    result["evidence"] = diagnose(Path(INPUT).read_bytes(), transferred)
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
