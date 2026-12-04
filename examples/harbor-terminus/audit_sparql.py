"""Check a sealed Harbor query on the public graph and an independent boundary graph."""

import argparse
import hashlib
import json
import re
import stat
import subprocess
from pathlib import Path
from uuid import uuid4

from sparql_audit_graph import graph

PUBLIC_HASH = "0b0b1f2c0ee7ea7ddc9382f94ff8181996ffa7be60a1651111c1f57b49e09a85"
PUBLIC_ROWS = {
    "Aristotle Tympas": ["GR"],
    "Orfeas Menis": ["GR", "US"],
    "Pepe Attanasio": ["GR", "PT"],
}
BOUNDARY_ROWS = {"Across": ["CA", "MT"], "Here": ["GR"]}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def score(rows, expected):
    if rows is None:
        return False
    observed = {}
    for name, countries in rows:
        if name in observed:
            return False
        observed[name] = sorted(countries.split(", "))
    return observed == expected


def run(image, script, query, ttl):
    container = "sparql-audit-" + uuid4().hex
    argv = [
        "docker",
        "run",
        "--rm",
        "--name",
        container,
        "--pull",
        "never",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        "65534:65534",
        "--cpus",
        "1",
        "--pids-limit",
        "32",
        "--memory",
        "384m",
        "--memory-swap",
        "384m",
        "--ulimit",
        "nofile=128:128",
        "-i",
        image,
        "python3",
        "-I",
        "-c",
        script,
    ]
    try:
        result = subprocess.run(
            argv,
            input=json.dumps({"query": query, "graph": ttl}).encode(),
            capture_output=True,
            timeout=30,
            check=True,
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        return {"error": "audit_wall_limit"}
    finally:
        state = subprocess.check_output(
            ["docker", "ps", "-aq", "--filter", f"name=^/{container}$"], timeout=10
        )
        if state.strip():
            subprocess.run(
                ["docker", "rm", "-f", container],
                capture_output=True,
                check=True,
                timeout=15,
            )


def audit(trial, public):
    binding = json.loads((trial / "image-binding.json").read_bytes())
    image = binding["images"]["agent"]
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("Expected a sealed local image ID")
    ttl = public.read_bytes()
    if sha(ttl) != PUBLIC_HASH:
        raise ValueError("Unexpected public graph")
    script = Path(__file__).with_name("run_sparql.py").read_bytes()
    graphs = {
        "public": (ttl.decode(), PUBLIC_ROWS),
        "boundary": (graph(), BOUNDARY_ROWS),
    }
    output = trial / "artifacts/app/solution.sparql"
    receipt = {
        "trial": trial.name,
        "image": image,
        "runner_sha256": sha(script),
        "artifact_sha256": None,
        "checks_passed": False,
        "graphs": {},
    }
    if any(p.is_symlink() for p in (output, output.parent, output.parent.parent)):
        return {**receipt, "reason": "unexpected_symlink"}
    if not output.exists():
        return {**receipt, "reason": "missing_artifact"}
    info = output.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
        return {**receipt, "reason": "outside_audited_file_bounds"}
    data = output.read_bytes()
    receipt["artifact_sha256"] = sha(data)
    try:
        query = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return {**receipt, "reason": "not_utf8"}
    for name, (text, expected) in graphs.items():
        observed = run(image, script.decode(), query, text)
        receipt["graphs"][name] = {
            "graph_sha256": sha(text.encode()),
            "expected": expected,
            **observed,
            "passed": score(observed.get("rows"), expected),
        }
    receipt["checks_passed"] = all(g["passed"] for g in receipt["graphs"].values())
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("public_graph", type=Path)
    a = parser.parse_args()
    print(
        json.dumps(audit(a.trial.resolve(), a.public_graph), indent=2, sort_keys=True)
    )
