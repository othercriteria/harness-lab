"""Receiver-owned evidence links for the static review rehearsal. CPU only."""

import argparse
import json
import re
from copy import deepcopy
from pathlib import Path

from harness_lab.delegation.artifacts import digest, encoded, relative_path
from harness_lab.verification.json_fields import validate

RESULTS = Path(__file__).resolve().parents[2] / "results"
EARLIER = RESULTS / "maintainer-requests-453.json"
STATIC = RESULTS / "static-review-410.json"
STUDY = RESULTS / "evidence-references-455.json"
IDENTITY = ("job_id", "package_id", "snapshot_id", "artifact_sha256")
# The contract includes the checker bytes frozen for #410 and #455. Use the
# digest of harness_lab/verification/json_fields.py at a2edb25 for replay only.
STUDY_CHECKER = "71142f43f5e1b98624bd36b53fbf467dcaeb587fe08ff19932a28ac02d151f7a"


def packet(value):
    """Exact public serialization used by the original reviews."""
    return json.dumps(value, indent=2, ensure_ascii=False).encode()


def record_links(inputs, subject, archive):
    """Compare only approved public fields with independently pinned originals."""
    tool = subject["tool"]
    if (
        archive["job_id"] != subject["job_id"]
        or archive["subject"]["artifact_sha256"] != subject["artifact_sha256"]
        or not re.fullmatch(r"tool-[0-9]{3}", tool)
    ):
        raise ValueError("Different historical subject")
    records = {}
    links = {}
    for code, kind in (("Q", "request"), ("R", "result")):
        name = f"{tool}.{kind}.json"
        original = archive["records"][name].encode()
        pin = subject[kind + "_sha256"]
        if digest(original) != pin:
            raise ValueError("Original record differs from receiver pin")
        records[kind] = json.loads(original)
        status = "absent"
        if name in inputs:
            status = "exact digest match" if inputs[name] == pin else "DIGEST MISMATCH"
        links[code] = f"{name} vs pinned {kind} for {tool}: {status}."

    result = records["result"]
    invocation = {
        "command": records["request"]["arguments"]["command"],
        "returncode": result["returncode"],
    }
    captured = {k: result[k] for k in ("stdout", "stderr")}
    for code, name, fields in (
        ("I", "invocation.json", invocation),
        ("O", "captured.json", captured),
    ):
        if name in inputs:
            status = (
                "receiver verified projection"
                if inputs[name] == digest(packet(fields))
                else "PROJECTION MISMATCH"
            )
            links[code] = f"{name}: {status} of {tool} ({', '.join(fields)} only)."
    return links


def return_link(inputs, parent, response, subject):
    """Bind the actual file delta, earlier request and independently chosen reply."""
    decision = response["receiver"]
    additions = response["additional_files"]
    if decision not in ("supply", "decline") or (decision == "supply") != bool(
        additions
    ):
        raise ValueError("Inconsistent disclosure")
    before = parent["inputs"]
    if (
        "return.json" in before
        or "return.json" in additions
        or before.keys() & additions.keys()
        or response["first"] != {k: parent[k] for k in IDENTITY}
        or response["review"] != parent["advice"]
        or response["subject"] != subject
        or inputs != before | additions | {"return.json": digest(packet(response))}
    ):
        raise ValueError("Return does not match the parent and disclosed files")
    names = ", ".join(relative_path(k) for k in sorted(additions))
    action = f"supplied {names}" if names else "declined, no new evidence files"
    return f"return.json: receiver {action} for job {parent['job_id']}. Disclosure only. No Verifier verdict."


def brief_with_links(brief, shape, links, *, subject=None):
    shape = deepcopy(shape)
    shape["json-fields"]["fields"]["citations"] = {
        "min_items": 1,
        "max_items": len(links),
    }
    lines = [
        brief,
        "",
        "Receiver reference key for this packet. These facts describe identity and disclosure only.",
        *(f"{key}: {value}" for key, value in links.items()),
        "In citations list the relevant keys as strings. Explain what the evidence establishes and what remains uncertain. Leave digest comparisons and disclosure accounting to the receiver.",
    ]
    if subject is not None:
        lines.insert(
            3,
            (
                f"Scope: job {subject['job_id']}, {subject['tool']} in case.json. "
                "The receiver checked projections against the originals pinned by that subject's "
                "request_sha256 and result_sha256, even when the originals are absent from this packet. "
                "This binds only the listed fields. A mismatched file has no such link."
            ),
        )
    return "\n".join(lines), shape


def panel(earlier, static):
    """Rebuild the selected public manifests. Never pass the archive to the model."""
    jobs = static["jobs"]
    cases = {}
    for name in (
        "split-2",
        "split-4",
        "split-5",
        "split-7",
        "back-1",
        "reply-5",
        "reply-7",
        "excerpt",
        "crossed",
        "partial",
    ):
        basis = {"excerpt": "split-5", "crossed": "split-2", "partial": "reply-5"}.get(
            name, name
        )
        row = jobs[basis]
        claim = earlier["plan"]["cases"]["case-" + basis[-1]]["claim"]
        subject = claim["subject"]
        inputs = dict(row["inputs"])
        if name == "excerpt":
            inputs = earlier["jobs"]["case-2"]["inputs"].copy()
        if name == "crossed":
            del inputs["captured.json"]
            inputs["tool-005.result.json"] = jobs["split-4"]["inputs"][
                "tool-003.result.json"
            ]
        if inputs["case.json"] != digest(packet(claim)):
            raise ValueError("Changed claim")
        response = None
        links = {}
        if "prior" in row:
            parent = jobs[
                {"back-1": "case-1", "reply-5": "split-5", "reply-7": "split-7"}[basis]
            ]
            response = dict(
                subject=subject,
                first=row["prior"],
                review=parent["advice"],
                receiver=row["receiver"],
                additional_files=row["additional_files"],
            )
            if name == "reply-5":
                response["scope"] = (
                    "The original piped request and result are available. "
                    "No separate unpiped output or Python exit status was recorded."
                )
            if name == "partial":
                del inputs["tool-005.result.json"]
                response["additional_files"] = {
                    "tool-005.request.json": inputs["tool-005.request.json"]
                }
                response["scope"] = (
                    "Only the original request is supplied. The result is withheld."
                )
                inputs["return.json"] = digest(packet(response))
            links["D"] = return_link(inputs, parent, response, subject)
        if "tool" in subject:
            links.update(record_links(inputs, subject, earlier["source_records"]))
        else:
            complete = earlier["plan"]["cases"]["case-6"]
            if complete["claim"] != claim:
                raise ValueError("Different source question")
            for code, path in (
                ("C", "examples/harbor-terminus/worker_loop.py"),
                ("H", "harness_lab/tools/command_timeout.py"),
            ):
                if inputs[path] != complete["visible"][path]:
                    raise ValueError("Different source snapshot")
                links[code] = f"{path}: exact match to receiver's pinned source."
        cases[name] = dict(
            basis=basis, inputs=inputs, links=links, response=response, claim=claim
        )
    return cases


def check_report(row, case, basis, *, linked, scoped=False):
    """Recompute this study's nonexecutable snapshot and public contract."""
    inputs = case["inputs"]
    snapshot = digest(
        encoded(
            {
                "version": 2,
                "inputs": inputs,
                "executable_bits": dict.fromkeys(inputs, 0),
                "base": inputs | {"review.json": None},
                "allowed_write_paths": ["review.json"],
            }
        )
    )
    brief, shape = basis["contract_brief"], basis["shape"]
    if linked:
        brief, shape = brief_with_links(
            brief,
            shape,
            case["links"],
            subject=case["claim"]["subject"] if scoped else None,
        )
    profile = "static-review-v1"
    contract = digest(
        encoded(
            {
                "snapshot_id": snapshot,
                "brief_sha256": digest(brief.encode()),
                "public_conditions": {
                    "json-fields": shape["json-fields"]
                    | {"checker_sha256": STUDY_CHECKER}
                },
                "tool_profile": profile,
            }
        )
    )
    if (
        row["inputs"] != inputs
        or row["snapshot_id"] != snapshot
        or row["contract"] != contract
        or row["tool_profile"] != profile
        or row.get("prior") != basis.get("prior")
        or any(
            row[key] != basis[key]
            for key in ("recipe", "seed", "task_limit_s", "verification_reserve_s")
        )
    ):
        raise ValueError("Wrong review packet or conditions")
    review = row["review"]
    if any(
        row[key] != review[key] for key in ("job_id", "package_id", "artifact_sha256")
    ):
        raise ValueError("Outer review belongs to another job")
    report = row["advice"]
    validate(packet(report), shape["json-fields"]["fields"])
    # An observed failure is data. Keep the rest of the panel inspectable.
    return sorted(set(report.get("citations", [])) - case["links"].keys())


def check_artifact(row):
    """New reports all used write_file's compact UTF-8 object serialization."""
    manifest = row["manifest"]
    data = json.dumps(row["advice"], ensure_ascii=False).encode()
    (change,) = manifest["changes"]
    if (
        digest(encoded(manifest) + b"\n") != row["artifact_sha256"]
        or manifest["snapshot_id"] != row["snapshot_id"]
        or change["path"] != "review.json"
        or change["operation"] != "add"
        or change["after_sha256"] != digest(data)
    ):
        raise ValueError("Changed review artifact")


def replay():
    study = json.loads(STUDY.read_bytes())
    earlier, static = EARLIER.read_bytes(), STATIC.read_bytes()
    plan = study["plan"]
    if digest(earlier) != plan["earlier"] or digest(static) != plan["source"]:
        raise ValueError("Changed reference study")
    static = json.loads(static)
    cases = panel(json.loads(earlier), static)
    jobs = study["jobs"]
    followup = study["followup"]["order"] + study["extra"]["order"]
    if set(jobs) != set(plan["order"] + followup) or set(cases) != set(
        plan["expectations"]
    ):
        raise ValueError("Incomplete review panel")
    for row in jobs.values():
        check_artifact(row)
    pairs = {}
    for name, case in cases.items():
        basis = static["jobs"][case["basis"]]
        plain = basis if name == case["basis"] else jobs["plain-" + name]
        linked = jobs[name]
        check_report(plain, case, basis, linked=False)
        linked["unknown_keys"] = check_report(linked, case, basis, linked=True)
        scoped = jobs.get("scoped-" + name)
        if scoped:
            scoped["unknown_keys"] = check_report(
                scoped, case, basis, linked=True, scoped=True
            )
        pairs[name] = (case, plain, linked, scoped)
    return pairs


def comparison(case, plain, linked, scoped):
    """Keep untrusted interpretations separate from receiver facts."""
    facts = {
        "subject": case["claim"]["subject"],
        "references": case["links"],
        "snapshot_id": linked["snapshot_id"],
    }
    if response := case["response"]:
        facts["requesting_review"] = response["first"]
        facts["disclosure"] = response["receiver"]
        facts["additional_evidence"] = response["additional_files"]
    reports = {"without_references": plain, "with_references": linked}
    if scoped:
        reports["explicit_scope"] = scoped
    return dict(
        receiver=facts,
        unknown_keys={
            k: row["unknown_keys"]
            for k, row in reports.items()
            if "unknown_keys" in row
        },
        earlier_question=response["review"]["request"] if response else None,
        claim=case["claim"]["claim"],
        reports={k: row["advice"] for k, row in reports.items()},
        outer_assessment={k: row["review"]["notes"] for k, row in reports.items()},
    )


def citations(row):
    missing = row["unknown_keys"]
    return ", ".join(
        key if key not in missing else f"INVALID({key})"
        for key in row["advice"]["citations"]
    )


def main():
    pairs = replay()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=pairs)
    args = parser.parse_args()
    if args.case:
        print(json.dumps(comparison(*pairs[args.case]), indent=2))
        return
    print("case       | finding without -> with references | prompt delta | citations")
    for name, (_, plain, linked, scoped) in pairs.items():
        first, second = (row["advice"] for row in (plain, linked))
        field = "finding" if "finding" in first else "decision"
        delta = linked["metrics"]["first_prompt"] - plain["metrics"]["first_prompt"]
        print(
            f"{name:10} | {first[field]:12} -> {second[field]:12} | {delta:+5} | {citations(linked)}"
        )
        if scoped:
            extra = scoped["metrics"]["first_prompt"] - plain["metrics"]["first_prompt"]
            print(
                f"  scoped   | {'':12} -> {scoped['advice'][field]:12} | {extra:+5} | {citations(scoped)}"
            )


if __name__ == "__main__":
    main()
