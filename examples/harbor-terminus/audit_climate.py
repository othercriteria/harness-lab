"""Run only inside a fresh disposable climate verifier with submitted files."""

import json
import subprocess
import sys
from pathlib import Path


def main():
    # Unequal group sizes, interleaved stations, non-ASCII text and new means.
    csv = Path("/app/climate_analyzer/sample_data/climate_data.csv")
    csv.write_text(
        "date,station_id,station_name,temperature\n"
        "2020-01-01,102,Montréal,-4.0\n"
        "2020-01-01,101,Malmö,10.0\n"
        "2020-01-02,102,Montréal,-1.0\n"
        "2020-01-02,101,Malmö,15.0\n"
        "2020-01-03,102,Montréal,1.0\n",
        encoding="utf-8",
    )
    expected = sorted(
        ["Station 101 mean temperature: 12.5°C", "Station 102 mean temperature: -1.3°C"]
    )
    # Run from outside /app as a separate portability diagnostic.
    for cwd in ("/app", "/tmp"):
        result = subprocess.run(
            [sys.executable, "/app/analyze_climate_modern.py"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
        )
        matches = (
            result.returncode == 0 and sorted(result.stdout.splitlines()) == expected
        )
        print(
            json.dumps(
                dict(
                    cwd=cwd,
                    exit=result.returncode,
                    exact_lines=matches,
                    stdout=result.stdout[:500],
                    stderr=result.stderr[:500],
                )
            )
        )


if __name__ == "__main__":
    main()
