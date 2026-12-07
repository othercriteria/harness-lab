"""Maintainer-side receipt for a reviewed proposal and its latest observed receiving PR."""

import argparse
import fcntl
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from harness_lab.delegation.artifacts import digest, read_file, relative_path
from harness_lab.delegation.job import STORE, atomic, job_path, now
from harness_lab.delegation.landing import landing_facts

PULL = re.compile(r"https://github\.com/[\w.-]+/[\w.-]+/pull/[1-9][0-9]*", re.ASCII)
OID = re.compile(r"[0-9a-f]{40}")


def validate(record, job_id, review_sha):
    if (
        record["job_id"] != job_id
        or record["review_sha256"] != review_sha
        or not PULL.fullmatch(record["pr"])
        or not all(
            OID.fullmatch(record[field]) for field in ("revision", "tree", "head")
        )
        or record["state"] not in ("OPEN", "CLOSED", "MERGED")
        or (
            record.get("merge_commit") is not None
            and (
                record["state"] != "MERGED" or not OID.fullmatch(record["merge_commit"])
            )
        )
        or not isinstance(record["checks"], str)
        or not 0 < len(record["checks"].strip()) <= 2000
        or datetime.fromisoformat(record["observed_at"]).tzinfo is None
    ):
        raise ValueError("Receiving record is invalid or belongs to another review")
    return record


def reviewed_tree(checkout, revision, manifest, directory):
    """Compare the delivered paths, including deletions and modes, in the named commit."""
    if not OID.fullmatch(revision):
        raise ValueError("Supply a full commit ID")

    def git(*args, data=None):
        return subprocess.check_output(
            ["git", "-C", checkout, *args], input=data
        ).strip()

    if git("cat-file", "-t", revision) != b"commit":
        raise ValueError("Proposed revision must be a commit")
    for change in manifest["changes"]:
        path = relative_path(change["path"])
        entry = git("ls-tree", revision, "--", path)
        expected = change["after_sha256"]
        if expected is None and not entry:
            continue
        if expected is not None and entry:
            content = read_file(directory / "files", path)
            mode = b"100755" if change["executable_bits"] else b"100644"
            header = entry.split(b"\t", 1)[0].split()
            if digest(content) == expected and header == [
                mode,
                b"blob",
                git("hash-object", "--stdin", data=content),
            ]:
                continue
        raise ValueError(
            f"Proposed revision differs from the reviewed artifact at {path}"
        )
    return git("rev-parse", revision + "^{tree}").decode()


def observe(pr):
    if not PULL.fullmatch(pr):
        raise ValueError("Supply a GitHub pull request URL")
    remote = json.loads(
        subprocess.check_output(
            ["gh", "pr", "view", pr, "--json", "url,headRefOid,state,mergeCommit"],
            timeout=30,
        )
    )
    if remote["url"] != pr:
        raise ValueError("Receiving PR identity changed")
    return {
        "head": remote["headRefOid"],
        "state": remote["state"],
        "merge_commit": (remote.get("mergeCommit") or {}).get("oid"),
        "observed_at": now(),
    }


def record_delivery(
    job_id, *, pr=None, revision=None, checkout=None, checks=None, store=STORE
):
    root = job_path(job_id, store)
    # Serialize observations per delivery so a slower observer cannot overwrite a newer one.
    with (root / "delivery.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        facts = landing_facts(job_id, store)
        review_sha = facts["application"]["review_sha256"]
        path = root / "delivery.json"
        if pr is None:
            record = validate(
                json.loads(read_file(root, path.name)), job_id, review_sha
            )
        else:
            if path.exists():
                raise ValueError(
                    "Delivery already recorded; refresh the existing proposal"
                )
            review = facts["review"]
            directory = root / review.get("artifact", "artifact")
            raw = read_file(directory, "artifact.json")
            if digest(raw) != review["artifact_sha256"]:
                raise ValueError("Reviewed artifact changed")
            record = {
                "job_id": job_id,
                "review_sha256": review_sha,
                "pr": pr,
                "revision": revision,
                "tree": reviewed_tree(checkout, revision, json.loads(raw), directory),
                "checks": checks,
            }
        observation = observe(record["pr"])
        if pr is not None and revision != observation["head"]:
            repo, number = pr.removeprefix("https://github.com/").split("/pull/")
            commits = subprocess.check_output(
                [
                    "gh",
                    "api",
                    "--paginate",
                    f"repos/{repo}/pulls/{number}/commits",
                    "--jq",
                    ".[].sha",
                ],
                text=True,
                timeout=45,
            ).splitlines()
            if revision not in commits:
                raise ValueError("Proposed commit is absent from the receiving PR")
        record.update(observation)
        validate(record, job_id, review_sha)
        atomic(path, record)
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job")
    parser.add_argument("--pr")
    parser.add_argument("--checkout", type=Path)
    parser.add_argument("--revision", help="Full commit checked by the Maintainer")
    parser.add_argument(
        "--checks", help="Independent checks on that revision and their outcomes"
    )
    args = parser.parse_args()
    fields = (args.pr, args.checkout, args.revision, args.checks)
    if any(fields) and not all(fields):
        parser.error(
            "Supply --pr, --checkout, --revision and --checks together, or only JOB to refresh"
        )
    print(
        json.dumps(
            record_delivery(
                args.job,
                pr=args.pr,
                checkout=args.checkout,
                revision=args.revision,
                checks=args.checks,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
