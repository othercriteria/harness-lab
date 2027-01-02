"""Recompute the fixed-length comparison from the published measurements."""

import csv
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent


def table(name):
    with (ROOT / name).open() as source:
        return list(csv.DictReader(source))


def fixed(rows):
    # The calls and perception questions have a separate 512-token cap.
    return {
        key: row
        for key, row in rows.items()
        if key.startswith(("short-", "long-"))
        and not key.endswith(("-call", "-red", "-blue"))
        and int(row["generated"]) == 192
    }


def report(arm, rows):
    selected = fixed(rows)
    if not selected:
        return
    base = selected.values()
    seconds = sum(float(row["decode_ms"]) for row in base) / 1000
    rate = 192 * len(selected) / seconds
    wall = sum(float(row["wall_ms"]) for row in base) / 1000
    prompt = sum(float(row["prefill_ms"]) for row in base) / 1000
    preflight = median(float(row["preflight_ms"]) for row in rows.values())
    print(
        f"{arm:10} {len(selected):4} {rate:8.1f} {wall:8.2f} {prompt:9.2f} {preflight:12.1f}"
    )


def main():
    runs = {row["arm"]: {} for row in table("servers.csv")}
    measurements = table("requests.csv")
    for row in measurements:
        arm, key = row["arm"], row["key"]
        if key in runs[arm]:
            raise ValueError(f"Duplicate observation {arm}/{key}")
        runs[arm][key] = row

    print("arm           n    tok/s   wall s  prompt s  count p50 ms")
    for arm, rows in runs.items():
        report(arm, rows)
    for field in ("valid_call", "correct_color", "correct_text"):
        checks = [row[field] for row in measurements if row[field]]
        print(f"{field} {checks.count('True')}/{len(checks)}")
    drift = sum(row["prompt"] != row["count"] for row in measurements)
    print(f"Count disagreements {drift}/{len(measurements)}")


if __name__ == "__main__":
    main()
