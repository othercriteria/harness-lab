"""Print one synthetic reader view. Commands and outputs are inert data."""

import argparse
import json
from pathlib import Path


def view(case, *, history=False):
    handoff = case["handoff"]
    cited = {item["observation_id"] for item in handoff["evidence"]}
    return {
        "handoff": handoff,
        "observations": [
            row for row in case["observations"] if history or row["id"] in cited
        ],
    }


def main():
    cases = json.loads(Path(__file__).with_name("cases.json").read_bytes())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=cases)
    parser.add_argument("--history", action="store_true", help="include earlier checks")
    args = parser.parse_args()
    print(json.dumps(view(cases[args.case], history=args.history), indent=2))


if __name__ == "__main__":
    main()
