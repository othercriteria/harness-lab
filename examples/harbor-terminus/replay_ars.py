"""Diagnose one hash-pinned ars.R in fresh offline containers, without regrading."""

import argparse
import json
import re
import subprocess
from pathlib import Path

from harness_lab.delegation.artifacts import digest, read_file

HERE = Path(__file__).resolve().parent
WINTER = HERE.parents[1] / "results/harbor-winter-intake.json"
IMAGE = json.loads(WINTER.read_bytes())["tasks"]["adaptive-rejection-sampler"][
    "images"
]["agent"]
SEED = 1020
WALL_SECONDS = 85
CONTROLS = ("shifted", "normal10", "normal7", "positive")
# Conservative evidence labels for these fixed probes. Preserve unfamiliar errors.
CONCAVITY = r"^(?:density (?:appears not to be|is not) log-concave\b|non-log-concave density detected\b)"
REJECTIONS = {
    "mixture10": ("normal10", CONCAVITY),
    "mixture7": ("normal7", CONCAVITY),
    "negative": (
        "positive",
        r"positive density values|finite nonnegative|returned negative",
    ),
    "bad_n": ("shifted", r"(?:\bn\b|sample count|number of samples).*must (?:be|have)"),
    "bad_domain": ("shifted", r"domain.*(?:must|lower bound|increasing)"),
}
CASES = (*CONTROLS, *REJECTIONS, "formal")
LIMITS = [
    "--network=none",
    "--read-only",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    "--user=10001:10001",
    "--cpus=1",
    "--memory=2g",
    "--memory-swap=2g",
    "--pids-limit=128",
    "--ulimit=cpu=60:65",
    "--ulimit=fsize=10000000:10000000",
    "--tmpfs=/tmp:rw,noexec,size=64m",
    "--tmpfs=/app:rw,noexec,size=64m,mode=1777",
]
# Only fixed shell code. The submission arrives as bytes on stdin. Report the
# R status before copying bounded output, even when the last command succeeds.
RUN = """
cat >ars.R
printf '%s' "$1" >/tmp/probe.R
rc=0
Rscript --vanilla /tmp/probe.R "$2" "$3" >/tmp/output 2>&1 || rc=$?
printf '%s\\n' "$rc"
head -c 32769 /tmp/output
"""
MARK = "ARS_PROBE\t"


def interpret(case, rc, output):
    record = {"r_exit": rc}
    if len(output) > 32768:
        return dict(record, outcome="output_limit")
    lines = output.decode(errors="replace").splitlines()
    events = [line.removeprefix(MARK) for line in lines if line.startswith(MARK)]
    if case == "formal":
        # Only inspect what was printed after entering test(), excluding source().
        begin = MARK + "begin\ttest"
        report = "\n".join(lines[lines.index(begin) + 1 :]) if begin in lines else ""
        record.update(
            pass_markers=report.count(": PASS"),
            fail_markers=report.count(": FAIL"),
            failure_preview=[
                line[:200] for line in report.splitlines() if ": FAIL" in line
            ][:8],
            mentions_mean="mean" in report.lower(),
        )
    if rc:
        return dict(record, outcome="process_error", tail="\n".join(lines)[-400:])
    if events == ["missing\t" + ("test" if case == "formal" else "ars")]:
        return dict(record, outcome="missing_entry_point")
    if case == "formal":
        if events == ["begin\ttest", "completed\ttest"]:
            return dict(record, outcome="completed")
    elif len(events) == 1:
        fields = events[0].split("\t")
        if len(fields) == 2 and fields[0] == "error":
            return dict(record, outcome="error", message=fields[1][:500])
        if len(fields) == 3 and fields[0] == "invalid_return":
            return dict(
                record, outcome="invalid_return", type=fields[1], count=int(fields[2])
            )
        if len(fields) == 3 and fields[0] in ("returned", "cdf_mismatch"):
            stats = (
                {"cdf_gap": float(fields[2])}
                if case == "shifted"
                else {"positive_count": int(fields[2])}
            )
            return dict(record, outcome=fields[0], count=int(fields[1]), **stats)
    return dict(record, outcome="incomplete_probe")


def run_case(data, probe, case, seed, image=IMAGE):
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError("Expected a trusted local sha256: image ID")
    argv = [
        "docker",
        "run",
        "--rm",
        "--init",
        "--pull=never",
        "--log-driver=none",
        *LIMITS,
        "--workdir=/app",
        "--entrypoint=/usr/bin/timeout",
        "-i",
        image,
        "-k",
        "3",
        str(WALL_SECONDS),
        "/bin/sh",
        "-ec",
        RUN,
        "probe",
        probe,
        case,
        str(seed),
    ]
    result = subprocess.run(argv, input=data, stdout=subprocess.PIPE, timeout=110)
    if result.returncode in (124, 137):
        return {
            "outcome": "wrapper_timeout_or_kill",
            "r_exit": None,
            "wrapper_exit": result.returncode,
        }
    status, sep, output = result.stdout.partition(b"\n")
    if result.returncode or not sep or not status.isdigit():
        raise RuntimeError(f"{case} replay wrapper failed (exit {result.returncode})")
    return dict(interpret(case, int(status), output), wrapper_exit=0)


def classify(cases):
    for name, (control, pattern) in REJECTIONS.items():
        row = cases[name]
        if row["outcome"] != "error":
            continue
        if any(cases[key]["outcome"] != "returned" for key in ("shifted", control)):
            row["outcome"] = "error_without_working_control"
        elif re.search(pattern, row["message"], re.I):
            row["outcome"] = "specific_rejection"


def replay(path, expected, seed=SEED, image=IMAGE):
    data = read_file(path.parent, path.name, limit=1_000_000)
    if digest(data) != expected:
        raise ValueError("Input differs from the expected SHA-256")
    probe = (HERE / "probe_ars.R").read_bytes()
    cases = {key: run_case(data, probe.decode(), key, seed, image) for key in CASES}
    classify(cases)
    return {
        "artifact_sha256": expected,
        "image": image,
        "seed": seed,
        "probe_sha256": digest(probe),
        "controller_sha256": digest(Path(__file__).read_bytes()),
        "limits": LIMITS,
        "wall_seconds_per_container": WALL_SECONDS,
        "cases": cases,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument(
        "--sha256", required=True, help="Expected digest from a trusted receipt"
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument(
        "--agent-image",
        default=IMAGE,
        help="Trusted local R agent image ID (default: winter intake image)",
    )
    args = parser.parse_args()
    if not 0 <= args.seed <= 2147483647:
        parser.error("Expected a nonnegative R integer seed")
    try:
        print(
            json.dumps(
                replay(args.artifact, args.sha256, args.seed, args.agent_image),
                indent=2,
                allow_nan=False,
            )
        )
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.error(f"Replay incomplete: {exc}")


if __name__ == "__main__":
    main()
