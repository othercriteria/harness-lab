"""Score chronological verdicts against per-task quotas using only the standard library."""

import argparse
import json
import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from harness_lab.observatory.workload import score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "receipt",
        type=Path,
        nargs="?",
        default=Path(__file__).resolve().parents[2]
        / "results/whole-workload-pilot.json",
    )
    packet = json.loads(parser.parse_args().receipt.read_bytes())
    for episode in packet["episodes"]:
        result = score(episode)
        if "score" in episode and result != episode["score"]:
            raise ValueError(f"Recorded score differs for {episode['name']}")
        print(
            json.dumps({"name": episode["name"], "clock": episode["clock"], **result})
        )


if __name__ == "__main__":
    main()
