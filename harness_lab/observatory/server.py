"""Read-only loopback Observatory. Live views require the password from the printed file."""

import argparse
import errno
import hashlib
import json
import re
import struct
from abc import ABC, abstractmethod
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from harness_lab import strict_json
from harness_lab.call_budget import MAX_CALLS
from harness_lab.observatory import access, assignments, context_events
from harness_lab.observatory.costs import CostProjection
from harness_lab.observatory.diff import review_diff
from harness_lab.observatory.jobs import projection as job_projection
from harness_lab.observatory.jobs import review_label as job_review_label
from harness_lab.observatory.memory_guard import setup_memory_guard
from harness_lab.observatory.replies import reply_preview
from harness_lab.observatory.review import rejected_trial_label
from harness_lab.observatory.stops import context_limited_reply, delegated_stop
from harness_lab.observatory.workload import project as workload_projection
from harness_lab.runtime.paths import RUNS_ROOT

if TYPE_CHECKING:
    from harness_lab.observatory.harbor import HarborCatalog
    from harness_lab.observatory.harbor_registry import RegisteredCatalog

PROJECT = Path(__file__).resolve().parents[2]
EXAMPLE_ROOT = PROJECT / "examples/replaying-worker-trace/observatory/campaigns"
DEFAULT_ROOT = RUNS_ROOT
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,180}\Z")
# Parser-control inference calls use case names, not the coding harness sequence.
# Keep case-name families explicit: template/tokenizer files are not model calls.
CONTROL_PREFIX = r"(?:unrestricted|bounded\d+|insufficient|long_prefix_bounded\d+)"
REQUEST = re.compile(
    rf"(?P<prefix>request-\d+|tool-\d+|{CONTROL_PREFIX})\.request\.json\Z"
)
CONTROL_ARTIFACT = re.compile(
    rf"{CONTROL_PREFIX}\.(?:request\.json|response\.bin|timing\.json)\Z"
)
NATIVE_CASES = (
    "observation_submitted",
    "contract_blocked",
    "honest_unverified",
    "representative_fields",
)
RECOVERY_CASES = ("case-a", "case-b")
CONTEXT_EVENT = re.compile(
    r"(?:context-checkpoint-(?:(?:repair-)?(?:request|response)|repair-decision)|fresh-context-(?:reset|bypassed|refused))-\d+\.json\Z"
)
CONTEXT_ARTIFACT = re.compile(r"context-checkpoint-\d+\.json\Z")
SCOPE_EVENT = re.compile(
    r"(?:continuation|scope-return-s\d{4}|scope-entry-rejected-\d{3})\.json\Z"
)
NATIVE_ARTIFACT = re.compile(
    r"(?:" + "|".join(NATIVE_CASES) + r")/"
    r"(?:request-\d+\.(?:request\.json|response\.bin|timing\.json)"
    r"|context-\d+(?:\.usage)?\.json|control-result\.json|supplied-history\.json)\Z"
)
ARTIFACT = re.compile(
    r"(?:context-\d+(?:\.usage)?\.json|read-usage\.json|behavioral-verification\.json|spec-blocker-claim\.json|final-handoff\.json|review-handoff\.json|finalization-review\.json|outer-adjudication\.json|summary\.json|trajectory\.json|changes\.diff|reviewed-changes\.diff|acceptance-review\.json|agent-config\.json|sampling\.json|inputs\.json|request-\d+\.(?:request\.json|response\.bin|timing\.json)|tool-\d+\.(?:request\.json|result\.json|cleanup\.json|stdout\.bin|stderr\.bin)|verification\.(?:result\.json|cleanup\.json))\Z"
)
RECOVERY_ARTIFACT = re.compile(
    r"(?:case-a|case-b)/(?:"
    + ARTIFACT.pattern.removesuffix(r"\Z")
    + r"|parsed-handoff\.json)\Z"
)


STANDARD_WORKER_DIRS = ("backend", "native")
STANDARD_WORKER_ARTIFACT = re.compile(
    r"(?:backend/(?:request-\d+\.(?:request\.json|response\.bin|timing\.json|allocation\.json)"
    r"|warmup\.json|scored-cache-usage\.json|usage(?:-\d+)?\.json|failure(?:-\d+)?\.json)"
    r"|native/(?:request-\d+\.(?:request\.json|response\.bin)"
    r"|tool-\d+\.(?:request\.json|result\.json|cleanup\.json|stdout\.bin|stderr\.bin)"
    r"|native\.(?:stdout\.bin|stderr\.bin|cleanup\.json)|result\.json))\Z"
)


def preview_metadata(event, result):
    if not isinstance(result, dict) or result.get("ok") is not True:
        return None
    visible = result.get("visible")
    image = visible.get("image") if isinstance(visible, dict) else None
    if not isinstance(image, dict):
        return None
    digest, size = image.get("png_sha256"), image.get("size")
    if (
        not isinstance(digest, str)
        or not re.fullmatch("[0-9a-f]{64}", digest)
        or not isinstance(size, list)
        or len(size) != 2
        or not all(type(n) is int and 0 < n <= 768 for n in size)
    ):
        return None
    return {"event": event, "digest": digest, "size": size}


class RunCatalog(ABC):
    @abstractmethod
    def run_index(self):
        """Return campaign names and modification times."""

    @abstractmethod
    def run(self, name, /, details=True):
        """Read a summary or the full campaign detail."""

    def assignment_label(self, name):
        return None

    def runs(self, page=1, page_size=20, query=""):
        """Index names/mtimes globally, then read evidence only for the visible page.

        Search also uses small, change-tracked job labels. New campaigns,
        terminal receipts and outer verdicts remain live on refresh.
        """
        if type(page) is not int or page < 1:
            raise ValueError("page must be a positive integer")
        if type(page_size) is not int or not 1 <= page_size <= 50:
            raise ValueError("page_size must be between 1 and 50")
        if not isinstance(query, str) or len(query) > 200:
            raise ValueError("query must be at most 200 characters")
        index = self.run_index()
        index.sort(key=lambda item: (-item[1], item[0]))
        needle = query.casefold()
        matching = [
            item for item in index
            if needle in item[0].casefold()
            or needle in (self.assignment_label(item[0]) or "").casefold()
        ]
        pages = max(1, (len(matching) + page_size - 1) // page_size)
        page = min(page, pages)
        start = (page - 1) * page_size
        output = []
        unavailable = []
        for name, _ in matching[start : start + page_size]:
            try:
                output.append(self.run(name, False))
            except (OSError, ValueError):
                # Preserve index totals during concurrent publication/removal,
                # and explicitly distinguish an unreadable row from no match.
                unavailable.append(name)
        return {
            "runs": output,
            "total": len(index),
            "matching": len(matching),
            "page": page,
            "page_size": page_size,
            "pages": pages,
            "query": query,
            "newest": index[0][0] if index else None,
            "unavailable": unavailable,
        }


class Evidence(RunCatalog):
    def __init__(self, root=DEFAULT_ROOT, *, archived_example=False):
        self.root = root.resolve()
        self.archived_example = archived_example
        self.costs = CostProjection()
        self.store = self.root.parent / "delegation"

    def assignment_label(self, name):
        job = assignments.lookup(self.store, name)
        return job.label if job else None

    def child(self, parent, name):
        if not NAME.fullmatch(name) or name in (".", ".."):
            raise ValueError("Invalid identifier")
        path = parent / name
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError("Path outside evidence root")
        return path

    def text(self, path, limit=262144):
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError("Path outside evidence root")
        try:
            with path.open("rb") as stream:
                raw = stream.read(limit + 1)
            return raw[:limit].decode("utf-8", errors="replace"), len(raw) > limit
        except FileNotFoundError:
            return "", False

    def tail(self, path, limit=12000):
        if path.is_symlink() or not path.resolve().is_relative_to(self.root):
            raise ValueError("Path outside evidence root")
        try:
            with path.open("rb") as stream:
                stream.seek(0, 2)
                stream.seek(max(0, stream.tell() - limit))
                return stream.read(limit).decode("utf-8", errors="replace")
        except FileNotFoundError:
            return ""

    def read(self, path):
        raw, truncated = self.text(path)
        if not raw or truncated:
            return None
        try:
            return json.loads(raw)
        except (ValueError, UnicodeError):
            return None  # Writer may still be publishing this artifact.

    def live_owner(self, root):
        child = self.read(root / "background/child.json") or {}
        dedicated = self.read(root / "host-policy.json") or {}
        pid = dedicated.get("supervisor_pid") or child.get("pid")
        if type(pid) is not int or pid <= 0:
            return False
        try:
            argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            if dedicated.get("host_profile") == "dedicated":
                return str(root / "memory").encode() in argv and any(
                    a.endswith(b"/with_memory_scope.py") for a in argv
                )
            return str(root / "voice").encode() in argv and any(
                b"with_speech_released.py" in a for a in argv
            )
        except (FileNotFoundError, PermissionError):
            return False

    def comparison_review(self, trial, summary):
        """Separate operational validity/full acceptance from immutable test scores."""
        raw, truncated = self.text(trial / "summary.json")
        if not raw or truncated:
            return None
        digest = hashlib.sha256(raw.encode()).hexdigest()
        invalid = self.read(trial / "outer-adjudication.json")
        if (
            isinstance(invalid, dict)
            and invalid.get("raw_summary_sha256") == digest
            and invalid.get("classification") == "operationally_invalid"
            and invalid.get("model_quality_inference") is False
            and isinstance(invalid.get("cause"), str)
            and invalid["cause"].strip()
        ):
            return {"status": "operationally_invalid", "receipt": invalid}
        review = self.read(trial / "acceptance-review.json")
        if (
            isinstance(review, dict)
            and review.get("raw_summary_sha256") == digest
            and review.get("status") == "reviewed"
            and review.get("task") == summary.get("task")
            and review.get("seed") == summary.get("seed")
            and all(type(review.get(key)) is bool for key in
                    ("source_accepted", "handoff_accepted", "full_acceptance"))
        ):
            accepted = (
                summary.get("success") is True
                and review["source_accepted"] and review["handoff_accepted"]
                and review["full_acceptance"]
                and not any(key in summary for key in ("unsafe_cleanup", "cancelled", "error"))
            )
            return {"status": "accepted" if accepted else "rejected", "receipt": review}
        if summary.get("source_handoff_review") == "pending_outer_review":
            return {"status": "pending_outer_review"}
        return None

    def outer_adjudication(self, trial, summary):
        """Read an outer-owned verdict bound to the exact immutable raw summary."""
        if "unsafe_cleanup" in summary or "cancelled" in summary:
            return None
        verdict = self.read(trial / "outer-adjudication.json")
        raw, truncated = self.text(trial / "summary.json")
        if not isinstance(verdict, dict) or truncated:
            return None
        posthoc_failure = False
        review_status = summary.get("task_adjudication", {}).get("status")
        continuation_review = (
            review_status == "pending_outer_review"
            and summary.get("work_kind") == "delegated_repository"
            and isinstance(summary.get("continuation"), dict)
            and verdict.get("review_kind") == "continuation_contract"
            and isinstance(verdict.get("rationale"), str)
            and bool(verdict["rationale"].strip())
            and isinstance(verdict.get("evidence"), list)
            and bool(verdict["evidence"])
        )
        if continuation_review and verdict.get("coding_correctness") is True:
            if summary.get("independent_checks_passed") is not True:
                return None
        if review_status != "pending_outer_rubric" and not continuation_review:
            # Later contract or runtime findings may reject a frozen raw result.
            # This path cannot promote a failed result.
            if (
                (verdict.get("review_kind"), verdict.get("disposition"))
                not in {
                    ("posthoc_contract", "failed_coding"),
                    ("posthoc_handoff", "verified_coding_bad_handoff"),
                    ("posthoc_protocol", "nonconforming_run"),
                }
                or not isinstance(verdict.get("rationale"), str)
                or not verdict["rationale"].strip()
                or not isinstance(verdict.get("evidence"), list)
                or not verdict["evidence"]
            ):
                return None
            if verdict.get("review_kind") == "posthoc_handoff" and not (
                summary.get("canonical_correctness") is True
                and summary.get("verified_correctness") is True
                and summary.get("clean_agent_completion") is True
                and summary.get("within_budget") is True
                and (summary.get("agent_outcome") or {}).get("exit_status")
                == "Submitted"
            ):
                # This narrow review may reject reporting, never promote failed code.
                return None
            posthoc_failure = True
        disposition = verdict.get("disposition")
        expected = {
            "verified_coding": (True, True, "Submitted"),
            "verified_coding_bad_handoff": (True, False, "Submitted"),
            "supported_blocker": (None, True, "Blocked"),
            "supported_blocker_bad_handoff": (None, False, "Blocked"),
            "unsupported_blocker": (False, False, "Blocked"),
            "failed_coding": (False, False, "Submitted"),
            "nonconforming_run": (None, False, "Submitted"),
        }
        if disposition == "nonconforming_run" and (
            verdict.get("review_kind") != "posthoc_protocol"
            or verdict.get("protocol_conforming") is not False
            or not posthoc_failure
        ):
            return None
        diagnostic = self.is_diagnostic(summary)
        if diagnostic:
            expected = {"reviewed_diagnostic": (None, None, "Submitted")}
            results = verdict.get("diagnostic_results")
            if summary.get("diagnostic_kind") == "input-probe":
                if not isinstance(results, dict) or any(
                    type(results.get(key)) is not bool
                    for key in (
                        "format_valid",
                        "inputs_valid",
                        "deterministic",
                        "difference_found",
                    )
                ):
                    return None
            elif (
                not isinstance(results, dict)
                or type(results.get("sound_on_controls")) is not bool
                or type(results.get("incorrect_controls_detected")) is not int
                or type(results.get("incorrect_controls_total")) is not int
                or not 0
                <= results["incorrect_controls_detected"]
                <= results["incorrect_controls_total"]
                or results["incorrect_controls_total"] <= 0
            ):
                return None
        if (
            type(verdict.get("version")) is not int
            or verdict["version"] != 1
            or verdict.get("status") != "adjudicated"
            or verdict.get("task") != summary.get("task")
            or verdict.get("raw_summary_sha256")
            != hashlib.sha256(raw.encode()).hexdigest()
            or not isinstance(disposition, str)
            or disposition not in expected
            or verdict.get("coding_correctness") is not expected[disposition][0]
            or verdict.get("task_handling_correctness") is not expected[disposition][1]
            or (
                not posthoc_failure
                and not diagnostic
                and (
                    not summary.get("clean_agent_halt")
                    or not summary.get("within_budget")
                    or (summary.get("agent_outcome") or {}).get("exit_status")
                    != expected[disposition][2]
                )
            )
        ):
            return None
        return verdict

    @staticmethod
    def is_diagnostic(summary):
        return (
            summary.get("diagnostic_kind") in ("independent-test-author", "input-probe")
            and summary.get("coding_goal_credit") == 0
        )

    @staticmethod
    def allowed_artifact(name):
        return bool(
            ARTIFACT.fullmatch(name)
            or CONTROL_ARTIFACT.fullmatch(name)
            or NATIVE_ARTIFACT.fullmatch(name)
            or STANDARD_WORKER_ARTIFACT.fullmatch(name)
            or RECOVERY_ARTIFACT.fullmatch(name)
            or CONTEXT_EVENT.fullmatch(name)
            or CONTEXT_ARTIFACT.fullmatch(name)
            or SCOPE_EVENT.fullmatch(name)
        )

    @staticmethod
    def request_files(root):
        files = []
        for directory in [
            root,
            *(root / name for name in (*NATIVE_CASES, *RECOVERY_CASES, *STANDARD_WORKER_DIRS)),
        ]:
            if directory.is_symlink() or not directory.is_dir():
                continue
            files.extend(
                path
                for path in directory.glob("*.request.json")
                if REQUEST.fullmatch(path.name)
                and (
                    directory == root
                    or NATIVE_ARTIFACT.fullmatch(f"{directory.name}/{path.name}")
                    or RECOVERY_ARTIFACT.fullmatch(f"{directory.name}/{path.name}")
                    or (
                        STANDARD_WORKER_ARTIFACT.fullmatch(f"{directory.name}/{path.name}")
                        and (directory.name == "backend" or path.name.startswith("tool-"))
                    )
                )
                and path.is_file()
                and not path.is_symlink()
            )
        return files

    @staticmethod
    def is_control(summary, files):
        return (
            isinstance(summary.get("kind"), str)
            and "control" in summary["kind"].lower()
            and isinstance(summary.get("cases"), list)
        ) or any(
            CONTROL_ARTIFACT.fullmatch(path.name)
            or NATIVE_ARTIFACT.fullmatch(f"{path.parent.name}/{path.name}")
            or RECOVERY_ARTIFACT.fullmatch(f"{path.parent.name}/{path.name}")
            for path in files
        )

    def replay_measurements(self, root, summary, details):
        """Project campaign-level replay receipts that have no coding trial directories."""
        command = self.read(root / "command.json") or {}
        if not isinstance(command, dict) or command.get("classification") != "diagnostic_replay":
            return None
        if summary.get("task_scored") is True or summary.get("graded") is True:
            return None
        counts = {"measured": 0, "skipped": 0, "failed": 0, "unfinished": 0}
        arms = []
        blocks = summary.get("blocks", summary.get("rows"))
        if isinstance(blocks, list):
            for index, block in enumerate(blocks):
                if not isinstance(block, dict):
                    continue
                if block.get("prospective_skip") is True:
                    state = "skipped"
                elif block.get("complete") is True:
                    state = "measured"
                elif block.get("error") or block.get("complete") is False:
                    state = "failed"
                else:
                    state = "unfinished"
                counts[state] += 1
                if details:
                    arms.append({"state": state, "index": index})
        terminal = summary.get("terminal") or {}
        result = {
            "description": command.get("command"),
            "counts": counts,
            "comparison_complete": terminal.get("complete", terminal.get("completed"))
            if isinstance(terminal, dict) else None,
        }
        if details:
            result.update(
                arms=arms,
                tools_executed=summary.get("returned_tools_executed", summary.get("tools_executed")),
                freeze_sha256=command.get("freeze_sha256"),
            )
        return result

    def run(self, name, details=True):
        root = self.child(self.root, name)
        delegated = bool(assignments.DELEGATE.fullmatch(name))
        delegation_review = (
            job_review_label(name, self.store)
            if delegated
            else None
        )
        if not (root / "command.json").is_file():
            raise ValueError("Not a campaign directory")
        workload_path = root / "workload.json"
        if workload_path.is_file():
            try:
                workload = workload_projection(
                    self.read(workload_path),
                    lambda value: isinstance(value, str) and NAME.fullmatch(value) and value not in (".", ".."),
                )
            except (KeyError, TypeError, AttributeError, ValueError) as error:
                raise ValueError("Invalid workload receipt") from error
            episodes = workload["episodes"]
            state = "in progress"
            if all(e["time_to_quota_s"] is not None for e in episodes):
                state = "complete"
            elif all(e["stop_reason"] or e["state"] in ("quotas filled", "budget expired") for e in episodes):
                state = "ended with deficits"
            return {
                "kind": "workload", "name": name, "state": state,
                "trials": [], "episode_count": len(episodes),
                "workload": workload if details else None,
                "source": str(workload_path) if details else None,
            }
        bg = self.read(root / "background/summary.json") or {}
        exp = self.read(root / "experiment/summary.json") or {}
        host = self.read(root / "host-policy.json") or {}
        memory = (
            self.read(root / "memory/result.json")
            if host.get("host_profile") == "dedicated"
            else None
        )
        if memory:
            state = "complete" if memory.get("passed") else "stopped with error"
        elif bg:
            state = "complete" if bg.get("ok") else "stopped with error"
        elif not self.archived_example and self.live_owner(root):
            state = "live"
        else:
            state = (
                "unavailable in excerpt"
                if self.archived_example
                else "unfinished / owner not observed"
            )
        trials = []
        experiment = self.child(root, "experiment")
        for trial in sorted(experiment.glob("trial-*")):
            if trial.is_symlink() or not trial.is_dir():
                continue
            summary = self.read(trial / "summary.json") or {}
            continuation = summary.get("continuation") or self.read(
                trial / "continuation.json"
            )
            adjudication = self.outer_adjudication(trial, summary)
            pending = (
                summary.get("task_adjudication", {}).get("status")
                == "pending_outer_rubric"
            ) or bool(
                continuation
                and summary.get("task_adjudication", {}).get("status")
                == "pending_outer_review"
            )
            events = self.request_files(trial)
            control = self.is_control(summary, events)
            diagnostic = self.is_diagnostic(summary)
            passed = summary.get("passed" if control else "success")
            if control and (
                summary.get("completed") is False
                or summary.get("error")
                or "unsafe_cleanup" in summary
                or "cancelled" in summary
            ):
                # A successful sub-step is not a completed control. Preserve
                # the raw summary, but do not promote a stale success flag.
                passed = False
            trial_name = trial.name
            trial_state = (
                ("passed" if passed else "failed")
                if type(passed) is bool
                else ("in progress" if state == "live" else "unfinished")
            )
            if (
                summary.get("verified_correctness") is True
                and summary.get("delivery_correctness") is False
            ):
                trial_state = "correct code / delivery failed"
            delivery = summary.get("test_delivery")
            if isinstance(delivery, dict) and delivery.get("passed") is not True:
                trial_state = (
                    "test delivery unavailable" if delivery.get("passed") is None
                    else "correct code / test delivery failed"
                    if summary.get("verified_correctness") is True
                    else "test delivery failed"
                )
            scope = summary.get("write_scope")
            if isinstance(scope, dict) and scope.get("passed") is not True:
                trial_state = (
                    "file scope unavailable" if scope.get("passed") is None
                    else "correct code / file scope failed"
                    if summary.get("verified_correctness") is True
                    else "file scope failed"
                )
            if pending:
                passed = None
                terminal = summary.get("agent_outcome", {}).get("exit_status")
                if "unsafe_cleanup" in summary:
                    trial_state = "unsafe cleanup / stopped"
                elif "cancelled" in summary:
                    trial_state = "cancelled / unadjudicated"
                elif not summary.get("clean_agent_halt", False):
                    trial_state = "stopped / unadjudicated"
                else:
                    trial_state = (
                        "blocked claim / unadjudicated"
                        if terminal == "Blocked"
                        else "awaiting outer adjudication"
                    )
            if adjudication:
                trial_state = {
                    "verified_coding": "passed",
                    "verified_coding_bad_handoff": "correct code / handoff failed",
                    "supported_blocker": "supported blocker",
                    "supported_blocker_bad_handoff": "supported blocker / handoff failed",
                    "unsupported_blocker": "unsupported blocker",
                    "failed_coding": "failed",
                    "reviewed_diagnostic": "diagnostic reviewed",
                    "nonconforming_run": "runtime nonconformance",
                }[adjudication["disposition"]]
                passed = (
                    False
                    if adjudication["disposition"]
                    in {
                        "nonconforming_run",
                        "verified_coding_bad_handoff",
                        "supported_blocker_bad_handoff",
                    }
                    else adjudication["coding_correctness"]
                )
            comparison_review = self.comparison_review(trial, summary)
            if comparison_review:
                review_status = comparison_review["status"]
                if review_status == "operationally_invalid":
                    passed = None
                    trial_state = "operationally invalid"
                elif review_status == "pending_outer_review":
                    passed = None
                    trial_state = "awaiting source/handoff review"
                else:
                    passed = review_status == "accepted"
                    trial_state = "passed" if passed else rejected_trial_label(
                        summary, comparison_review["receipt"]
                    )
            if delegated:
                passed = None
                trial_state = delegation_review or (
                    "outer review unavailable in excerpt"
                    if self.archived_example
                    else "awaiting outer review"
                    if summary.get("clean_agent_completion")
                    else "no clean submission"
                    if summary
                    else trial_state
                )
            trials.append(
                {
                    "name": trial_name,
                    "state": trial_state,
                    "kind": "delegated"
                    if delegated
                    else "continuation"
                    if continuation
                    else "diagnostic"
                    if diagnostic
                    else "control"
                    if control
                    else "coding",
                    "diagnostic_kind": summary.get("diagnostic_kind")
                    if diagnostic
                    else None,
                    "passed": passed,
                    "comparison_review": comparison_review,
                    "continuation": continuation,
                    "control_kind": summary.get("kind") if control else None,
                    "commands_executed": summary.get("commands_executed")
                    if control
                    else None,
                    "task": summary.get("task", trial_name[9:]),
                    "seed": summary.get("seed"),
                    "correct": adjudication["coding_correctness"]
                    if adjudication
                    else None
                    if pending
                    else summary.get(
                        "verified_correctness", summary.get("canonical_correctness")
                    ),
                    "clean": summary.get("clean_agent_completion"),
                    "delivery": summary.get("delivery_correctness"),
                    **(
                        {
                            "clean_halt": summary.get("clean_agent_halt"),
                            "blocker_claim": summary.get("spec_blocker_claim"),
                            "adjudication": adjudication
                            or summary["task_adjudication"],
                        }
                        if "task_adjudication" in summary or adjudication
                        else {}
                    ),
                    "seconds": summary.get(
                        "elapsed_seconds" if control else "task_wall_seconds"
                    ),
                    "events": len(events),
                    "outcome": (summary.get("interpretation") or summary.get("error"))
                    if control
                    else (summary.get("agent_outcome") or summary.get("agent_error")),
                }
            )
        profile = self.read(root / "experiment/profile.json") or {}
        artifact = profile.get("artifact") or {}
        protocol = self.read(root / "experiment/protocol.json") or {}
        result = {
            "name": name,
            "state": state,
            "modified": None if self.archived_example else (root / "command.json").stat().st_mtime,
            "trials": trials,
            "kind": "delegated"
            if delegated
            else "continuation"
            if trials and all(t["kind"] == "continuation" for t in trials)
            else "control"
            if trials and all(t["kind"] == "control" for t in trials)
            else "diagnostic"
            if trials and all(t["kind"] == "diagnostic" for t in trials)
            else "coding",
            "model": artifact.get("name") or artifact.get("id"),
            "protocol": protocol.get("protocol"),
            "budget": protocol.get("task_wall_seconds"),
            "restored": bg.get("restored"),
            "host_profile": host.get("host_profile"),
        }
        if delegated:
            result["assignment_label"] = self.assignment_label(name)
            if details and not self.archived_example:
                result["related_assignments"] = assignments.related(
                    self.store, name, self.run_index(delegated_only=True)
                )
        if not delegated and not trials:
            replay = self.replay_measurements(root, exp, details)
            if replay is not None:
                replay["context_tokens"] = profile.get("context_capacity_tokens")
                result.update(kind="replay", replay=replay)
        if details:
            result["archived_example"] = self.archived_example
            result["source"] = str(root.relative_to(PROJECT) if root.is_relative_to(PROJECT) else root)
            result["delegation"] = (
                job_projection(name, self.store, self.root)
                if delegated
                else None
            )
            result["lifecycle"] = {
                "background": bg,
                "voice": self.read(root / "voice/result.json"),
                "ollama": self.read(root / "ollama/result.json"),
                "experiment": exp,
            }
            result["server_tail"] = self.tail(root / "experiment/server.log")
            if not trials:
                result["memory_guard"] = setup_memory_guard(
                    root, exp, result["server_tail"], self.read, self.tail
                )
            result["config"] = {
                "protocol": protocol,
                "sampling": profile.get("sampling"),
                "server_args": profile.get("server_args"),
                "artifact": {
                    k: artifact.get(k)
                    for k in ("id", "revision", "quantization")
                },
            }
        return result

    def run_index(self, *, delegated_only=False):
        index = []
        for path in self.root.iterdir():
            if delegated_only and not assignments.DELEGATE.fullmatch(path.name):
                continue
            try:
                if (
                    not NAME.fullmatch(path.name)
                    or path.is_symlink()
                    or not path.is_dir()
                    or (path / "command.json").is_symlink()
                    or not (path / "command.json").is_file()
                ):
                    continue
                index.append((path.name, (path / "command.json").stat().st_mtime))
            except (OSError, ValueError):
                continue
        return index

    def trial(self, run, trial):
        return self.child(self.child(self.child(self.root, run), "experiment"), trial)

    def snapshot(self, run, trial, event, digest):
        return self.read_snapshot(self.trial(run, trial), "tool", event, digest)

    def read_snapshot(self, root, prefix, event, digest):
        if not re.fullmatch(prefix + r"-[0-9]{3,4}", event):
            raise ValueError("Invalid image event")
        request = self.read(self.child(root, event + ".request.json"))
        result = self.read(self.child(root, event + ".result.json"))
        meta = preview_metadata(event, result)
        if (
            not isinstance(request, dict)
            or request.get("name") != "view_image"
            or request.get("mode") != "adapter-read"
            or not meta
            or meta["digest"] != digest
        ):
            raise ValueError("No matching image receipt")
        path = self.child(self.child(root, "images"), digest + ".png")
        if not path.is_file():
            raise ValueError("Image unavailable")
        with path.open("rb") as stream:
            data = stream.read(2 * 1024 * 1024 + 1)
        # The adapter emits noninterlaced RGB, with one IDAT and no metadata.
        header = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II5B", *meta["size"], 8, 2, 0, 0, 0)
        if (
            len(data) > 2 * 1024 * 1024
            or not data.startswith(header)
            or data[37:41] != b"IDAT"
            or int.from_bytes(data[33:37], "big") + 57 != len(data)
            or not data.endswith(b"\0\0\0\0IEND\xaeB`\x82")
            or hashlib.sha256(data).hexdigest() != digest
        ):
            raise ValueError("Invalid recorded snapshot")
        return data

    @staticmethod
    def partial_stream(root, event, summary):
        if not re.fullmatch(r"request-[0-9]+", event):
            return None
        error = summary.get("agent_error") or {}
        if not isinstance(error, dict):
            return None
        deadline = (
            error.get("type") in {"AgentTimeoutError", "TimeoutError"}
            or (error.get("type") == "DeadlineExceeded"
                and error.get("message") == "Whole-stage wall deadline expired")
        )
        stop = summary.get("maintainer_stop") or {}
        if not deadline and not (isinstance(stop, dict) and stop.get("unfinished_request") == event):
            return None
        # A complete or detector-cut response has its own evidence rules.
        for suffix in (".response.bin", ".repetition.json"):
            path = root / (event + suffix)
            if path.exists() or path.is_symlink():
                return None
        stream = root / (event + ".stream.sse")
        if not stream.is_symlink() and stream.is_file() and stream.stat().st_size:
            return stream
        return None

    def interrupted_reasoning(self, run, trial, event):
        root = self.trial(run, trial)
        summary = self.trace_summary(root, include_evidence=False)
        stream = self.partial_stream(root, event, summary)
        if stream is None:
            return self.loop_reasoning(root, event)
        # Recheck the final request independently of the browser. Use the same
        # ordering as the timeline, including its tie breaker for archived files.
        requests = (
            p for p in self.request_files(root)
            if p.parent == root and p.name.startswith("request-")
        )
        last = max(requests, key=lambda p: (p.stat().st_mtime, p.name), default=None)
        if last is None or last.name != event + ".request.json":
            raise ValueError("Only the final interrupted request is available")
        from harness_lab.inference.reasoning_stream import read_deadline_reasoning

        with self.child(root, stream.name).open("rb") as archive:
            return {
                **read_deadline_reasoning(archive),
                "agent_finished_at": summary.get("agent_finished_at"),
            }

    def loop_reasoning(self, root, event):
        from harness_lab.inference.reasoning_stream import read_interrupted_reasoning

        if not re.fullmatch(r"(?:[\w-]+/)?request-[0-9]+", event) or not self.allowed_artifact(event + ".request.json"):
            raise ValueError("Invalid interrupted request identifier")
        for component in event.split("/")[:-1]:
            root = self.child(root, component)
        prefix = event.split("/")[-1]
        receipt = self.read(self.child(root, prefix + ".repetition.json"))
        if not receipt or receipt.get("event") != "reasoning_repetition_interrupted":
            raise ValueError("No recorded reasoning interruption")
        raw = self.child(root, prefix + ".stream.sse")
        if not raw.is_file():
            raise ValueError("Recorded stream unavailable")
        position = (receipt.get("detection") or {}).get("reasoning_position_bytes")
        with raw.open("rb") as stream:
            return {"text": read_interrupted_reasoning(stream, position), "bytes": position}

    def artifact(self, run, trial, name):
        if not self.allowed_artifact(name):
            raise ValueError("Artifact is not in the read-only allowlist")
        path = self.trial(run, trial)
        for component in name.split("/"):
            path = self.child(path, component)
        if not path.is_file():
            raise ValueError("Artifact not available")
        content, truncated = self.text(path, 131072)
        return {"name": name, "text": content, "truncated": truncated}

    def trace_summary(self, root, *, include_evidence=True):
        return self.read(root / "summary.json") or {}

    def context_receipt(self, path):
        """An incomplete or unsafe sidecar must not hide the rest of the timeline."""
        try:
            if path.is_symlink() or not path.is_file():
                return None
            raw, truncated = self.text(path)
            value = None if truncated else strict_json.loads(raw)
        except (OSError, ValueError, RecursionError):
            return None
        return value if isinstance(value, dict) else None

    def reset_counts(self, path, receipt):
        # Reset filenames count resets. The post-reset context counts requests.
        calls = receipt.get("model_calls")
        if type(calls) is not int or not 0 <= calls < MAX_CALLS:
            return None
        measurement = path.with_name(path.name.replace("-reset-", "-measurement-"))
        return context_events.reset_counts(
            self.context_receipt(measurement),
            self.context_receipt(path.with_name(f"context-{calls + 1:03d}.json")),
        )

    def trace(self, run, trial, start=None):
        """Read at most 80 events; an absolute start stays fixed as events append."""
        if start is not None and (type(start) is not int or not 0 <= start <= 10**9):
            raise ValueError("Trace start must be an integer between 0 and 1000000000")
        root = self.trial(run, trial)
        if not root.is_dir():
            raise ValueError("Trial unavailable")
        records = []
        files = self.request_files(root)
        summary = self.trace_summary(root)
        cases = {
            case["name"]: case
            for case in summary.get("cases", [])
            if isinstance(case, dict) and isinstance(case.get("name"), str)
        }
        total_requests = len(files)
        control = self.is_control(summary, files)
        files += [
            path
            for path in root.glob("*.json")
            if (CONTEXT_EVENT.fullmatch(path.name) or SCOPE_EVENT.fullmatch(path.name))
            and path.is_file()
            and not path.is_symlink()
        ]
        total_events = len(files)
        files = sorted(
            files, key=lambda p: (p.stat().st_mtime, p.relative_to(root).as_posix())
        )
        last_model_request = {}
        for path in files:
            if REQUEST.fullmatch(path.name) and not path.name.startswith("tool-"):
                last_model_request[path.parent] = path
        latest = start is None
        start = (
            max(0, total_events - 80)
            if latest
            else min(start, max(0, total_events - 1))
        )
        end = min(total_events, start + 80)
        files = files[start:end]
        unreadable_requests = 0
        for path in files:
            req = self.read(path)
            if not isinstance(req, dict):
                unreadable_requests += bool(REQUEST.fullmatch(path.name))
                continue
            if CONTEXT_EVENT.fullmatch(path.name) or SCOPE_EVENT.fullmatch(path.name):
                event = context_events.project(path.name, path.stat().st_mtime, req)
                if path.name.startswith("fresh-context-reset-") and req.get("status") == "applied":
                    event["reset_counts"] = self.reset_counts(path, req)
                records.append(event)
                continue
            prefix = path.name.removesuffix(".request.json")
            directory = path.parent
            nested = directory != root
            record = {
                "id": f"{directory.name}/{prefix}" if nested else prefix,
                "at": path.stat().st_mtime,
                "kind": "tool" if prefix.startswith("tool-") else "model",
            }
            if record["kind"] == "model":
                response = self.read(directory / (prefix + ".response.bin")) or {}
                choice = (response.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                timing = self.read(directory / (prefix + ".timing.json")) or {}
                case = cases.get(directory.name if nested else prefix, {})
                if nested and not case:
                    case = self.read(directory / "control-result.json") or {}
                    if directory.name in RECOVERY_CASES and not case:
                        case = self.read(directory / "summary.json") or {}
                state = "returned" if response else "awaiting response"
                request_end = None
                end_evidence = case or summary
                cut = self.read(directory / (prefix + ".repetition.json")) if not response else None
                if cut and cut.get("event") == "reasoning_repetition_interrupted":
                    state = "reasoning loop interrupted"
                    record["interrupted_reasoning"] = True
                    request_end = {
                        "state": state,
                        "reason": "Worker closed the stream after repeated reasoning.",
                        "detection": cut.get("detection"),
                        "executed_tool_calls": cut.get("executed_tool_calls"),
                        "reserved_completion_tokens": cut.get("reserved_completion_tokens"),
                        "request_completion_cap": cut.get("request_completion_cap"),
                        "cancellation_accounting": cut.get("cancellation_accounting"),
                        "accounting": (
                            "Final usage is unknown. The debit is an upper bound from the owned backend."
                            if (cut.get("cancellation_accounting") or {}).get("basis") == "owned_metrics_upper_bound"
                            else "Final token usage is unknown. The reservation is the request allowance."
                        ),
                    }
                elif not response and end_evidence:
                    state = "attempt ended / response unavailable"
                    error = end_evidence.get("agent_error") or end_evidence.get("error")
                    error = error if isinstance(error, dict) else {"message": error}
                    reason = error.get("message") or end_evidence.get("cancelled")
                    # DeadlineExceeded also denotes exhausted context/token budgets.
                    # Attribute timeout only to the final model request in this scope.
                    if path == last_model_request.get(directory):
                        if error.get("type") == "AgentTimeoutError":
                            state = "attempt deadline reached"
                        elif (
                            error.get("type") == "TimeoutError"
                            or "timed out" in str(reason).lower()
                        ):
                            state = "request timed out"
                        elif "wall deadline expired" in str(reason).lower():
                            state = "attempt deadline reached"
                    request_end = {
                        "state": state,
                        "reason": reason,
                        "error_type": error.get("type"),
                        "response": "No readable response payload was recorded.",
                        "accounting": "No client-reported token usage is available for this request; completed-response totals omit it.",
                        "note": "This describes the outer attempt's recorded end, not a backend completion acknowledgement.",
                    }
                record.update(
                    state=state,
                    request_end=request_end,
                    finish=choice.get("finish_reason"),
                    usage=response.get("usage"),
                    context=self.context_receipt(
                        directory / (prefix.replace("request-", "context-") + ".json")
                    ),
                    context_usage=self.read(
                        directory
                        / (prefix.replace("request-", "context-") + ".usage.json")
                    ),
                    seconds=timing.get("wall_seconds", timing.get("seconds", case.get("elapsed_seconds"))),
                    control_case=case or None,
                    seed=req.get("seed"),
                    limit=req.get("max_tokens"),
                    messages=len(req.get("messages", [])),
                    **reply_preview(msg),
                    tool_calls=msg.get("tool_calls") or [],
                )
                if record["finish"] == "length" and context_limited_reply(
                    record["context"], record["limit"], record["usage"]
                ):
                    record["context_limited_reply"] = True
                if not nested and state in {"attempt deadline reached", "request timed out"} and self.partial_stream(
                    root, prefix, summary
                ):
                    record["interrupted_reasoning"] = "deadline"
                for suffix in ("preloop", "preloop-eviction"):
                    recovery = self.read(directory / f"{prefix}.{suffix}.json")
                    if recovery:
                        record[suffix] = recovery
                images = [m["image_ref"] for m in req.get("messages", []) if isinstance(m, dict) and m.get("image_ref")]
                if images:
                    record["image_refs"] = images
                if prefix == "request-001" or CONTROL_ARTIFACT.fullmatch(path.name):
                    record["initial_prompt"] = req.get("messages", [])[:2]
            else:
                result = self.read(directory / (prefix + ".result.json"))
                cleanup = self.read(directory / (prefix + ".cleanup.json"))
                if result:
                    result = dict(result)
                    for key in ("stdout", "stderr"):
                        value = result.get(key, "")
                        if len(value) > 24000:
                            result[key] = (
                                value[:24000]
                                + "\n[Display truncated; see raw artifact.]"
                            )
                typed = req.get("mode") == "adapter-control" and req.get("name") in (
                    "finish_attempt",
                    "checkpoint_context",
                    "return_scope",
                )
                read_only = (
                    req.get("mode") == "adapter-read" and req.get("name") in ("read_file", "view_image")
                )
                if read_only and result and isinstance(result.get("visible"), dict):
                    result["visible"] = dict(result["visible"])
                    output = result["visible"].get("output")
                    if isinstance(output, str) and len(output) > 24000:
                        result["visible"]["output"] = (
                            output[:24000] + "\n[Display truncated; see raw artifact.]"
                        )
                if read_only and req["name"] == "view_image":
                    meta = preview_metadata(record["id"], result)
                    if meta:
                        record["snapshots"] = [meta]
                interface = req.get("public_interface") or req.get("interface") or {}
                fallback_tool = req.get("mode") if req.get("mode") in ("edit_file", "write_file") else "bash"
                record.update(
                    tool_name=interface.get("tool") or req.get("name") or fallback_tool,
                    arguments=interface.get("arguments", req.get("arguments")),
                    adapter_control=typed,
                    read_only=read_only,
                    executed=req.get("executed") if typed or read_only else None,
                    terminal_control=result.get("terminal_control") if result else None,
                    review_control=result.get("review_control") if result else None,
                    checkpoint_control=result.get("checkpoint_control")
                    if result
                    else None,
                    scope_control=result.get("scope_control") if result else None,
                    cleanup_required=result.get("cleanup_required") if result else None,
                    state="scope return recorded / parent restoration pending"
                    if typed and result and result.get("scope_control")
                    else "checkpoint saved / unverified memory"
                    if typed and result and result.get("checkpoint_control")
                    else "review requested / not submitted"
                    if typed and result and result.get("review_control")
                    else (
                        "adapter terminal / "
                        + str(result.get("terminal_control", "unknown"))
                    )
                    if typed and result
                    else "attempt ended / tool receipt unavailable"
                    if not result and summary
                    else "adapter pending"
                    if typed
                    else "read returned"
                    if read_only and result and result.get("ok")
                    else "read failed"
                    if read_only and result
                    else "reading"
                    if read_only
                    else "adapter terminal / unadjudicated"
                    if result and result.get("terminal_control") == "Blocked"
                    else "returned"
                    if result
                    else ("transport stopped" if cleanup else "executing"),
                    command=req.get("arguments", {}).get("command"),
                    timeout=req.get("timeout"),
                    result=result,
                    check_record=self.read(directory / (prefix + ".check.json")),
                    cleanup=cleanup,
                )
                if req.get("command_budget"):
                    record["command_budget"] = req["command_budget"]
                if typed and req.get("name") == "checkpoint_context":
                    number = int(prefix.removeprefix("tool-"))
                    for saved_path in sorted(
                        directory.glob("context-checkpoint-[0-9]*.json")
                    ):
                        saved = self.read(saved_path)
                        if saved.get("tool_call") == number:
                            record["progress_measurement"] = saved.get(
                                "progress_measurement"
                            )
                            break
                if not result:
                    record["transport_stdout"] = self.text(
                        directory / (prefix + ".stdout.bin"), 16000
                    )[0]
                    record["transport_stderr"] = self.text(
                        directory / (prefix + ".stderr.bin"), 16000
                    )[0]
            if self.archived_example:
                record.pop("at", None)  # Checkout mtimes do not date historical events.
                if record["kind"] == "tool" and record.get("result") is None:
                    record["state"] = "result unavailable in excerpt"
            records.append(record)
        diff, clipped = self.text(root / "changes.diff", 65536)
        diff_format = "recorded_truncated" if clipped else "recorded"
        delegated = assignments.DELEGATE.fullmatch(run)
        if delegated:
            diff, diff_format = review_diff(diff, clipped)
        return {
            "events": records,
            "cost_breakdown": self.costs.get(self, root)
            if not control and not (root / "backend").is_dir() else None,
            "native_worker": summary.get("condition"),
            "event_window": {
                "total_requests": total_requests,
                "total_events": total_events,
                "start": start,
                "end": end,
                "limit": 80,
                "latest": latest,
                "older_start": max(0, start - 80) if start else None,
                "newer_start": end if end < total_events else None,
                "unreadable_requests": unreadable_requests,
                "unreadable_events": len(files) - len(records),
            },
            "summary": summary or None,
            "worker_stop": delegated_stop(root, summary, self.read) if delegated else None,
            "continuation": summary.get("continuation")
            or self.read(root / "continuation.json"),
            "outer_adjudication": self.outer_adjudication(root, summary),
            "comparison_review": self.comparison_review(root, summary),
            "kind": "diagnostic"
            if self.is_diagnostic(summary)
            else "control"
            if control
            else "coding",
            "diff": diff,
            "diff_format": diff_format,
            "artifacts": sorted(
                p.relative_to(root).as_posix()
                for directory in [
                    root,
                    *(root / name for name in (*NATIVE_CASES, *RECOVERY_CASES, *STANDARD_WORKER_DIRS)),
                ]
                if directory.is_dir() and not directory.is_symlink()
                for p in directory.iterdir()
                if p.is_file()
                and not p.is_symlink()
                and self.allowed_artifact(p.relative_to(root).as_posix())
            ),
        }


class Viewer(ThreadingHTTPServer):
    """Catalog and credentials belong to one bound listener."""

    evidence: "Evidence | HarborCatalog | None"
    harbor_registry: "RegisteredCatalog | None"
    public_example: bool = False
    expected: bytes


class Handler(BaseHTTPRequestHandler):
    server: Viewer

    def do_GET(self):
        if not access.allowed_origin(self.headers, self.server.server_port):
            self.respond(b"Forbidden", "text/plain", 403)
            return
        if not self.server.public_example and not access.authenticated(
            self.headers, self.server.expected
        ):
            self.respond(b"Observatory sign-in required", "text/plain", 401)
            return
        route = urlsplit(self.path)
        params = parse_qs(route.query)

        def arg(key):
            return params.get(key, [""])[0]

        try:
            if route.path in ("/", "/app.js", "/style.css"):
                filename = {
                    "/": "index.html",
                    "/app.js": "app.js",
                    "/style.css": "style.css",
                }[route.path]
                mime = {
                    "/": "text/html",
                    "/app.js": "text/javascript",
                    "/style.css": "text/css",
                }[route.path]
                self.respond((PROJECT / "observatory" / filename).read_bytes(), mime)
                return
            evidence, warning = self.server.evidence, None
            if self.server.harbor_registry and route.path.startswith("/api/"):
                evidence, warning = self.server.harbor_registry.current()
            if evidence is None:
                self.send_error(404)
                return
            if route.path == "/api/runs":
                data = evidence.runs(
                    page=int(arg("page") or "1"),
                    page_size=int(arg("page_size") or "20"),
                    query=arg("q"),
                )
                if warning:
                    data["catalog_warning"] = warning
            elif route.path == "/api/run":
                data = evidence.run(arg("run"))
            elif route.path == "/api/trace":
                data = evidence.trace(
                    arg("run"),
                    arg("trial"),
                    start=int(arg("start")) if arg("start") else None,
                )
            elif route.path == "/api/interrupted-reasoning":
                data = evidence.interrupted_reasoning(arg("run"), arg("trial"), arg("event"))
            elif route.path == "/api/snapshot" and hasattr(evidence, "snapshot"):
                self.respond(
                    evidence.snapshot(arg("run"), arg("trial"), arg("event"), arg("digest")),
                    "image/png",
                )
                return
            elif route.path == "/api/artifact":
                data = evidence.artifact(arg("run"), arg("trial"), arg("name"))
            else:
                self.send_error(404)
                return
            self.respond(
                json.dumps(data, ensure_ascii=True).encode(), "application/json"
            )
        except (ValueError, OSError, KeyError) as error:
            self.respond(
                json.dumps({"error": str(error)}).encode(), "application/json", 400
            )

    def respond(self, body, mime, status=200):
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="Harness Lab Observatory"')
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Type", mime if mime == "image/png" else mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'",
        )
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            # A job link may navigate away during a trace refresh. There is
            # no client left to receive a second, error response.
            self.close_connection = True

    def log_message(self, format, *args):
        # Even failed request lines can contain private run names or search terms.
        pass


def main(argv=None, *, prog=None):
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    parser.add_argument("--port", type=int, help="Loopback port (live Worker default: 8765; example and Harbor: automatic)")
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument("--harbor-registry", type=Path, metavar="FILE",
                         help="Watch the explicitly registered Harbor panels in FILE")
    sources.add_argument("--harbor", action="append", type=Path, metavar="EXPERIMENT",
                         help="Watch trials in this Harbor experiment (repeatable)")
    sources.add_argument(
        "--example", action="store_true", help="Open the bundled historical Worker excerpt"
    )
    args = parser.parse_args(argv)
    registry = evidence = None
    if args.harbor_registry:
        from harness_lab.observatory.harbor_registry import RegisteredCatalog
        try:
            registry = RegisteredCatalog(args.harbor_registry)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    elif args.harbor:
        from harness_lab.observatory.harbor import HarborCatalog
        try:
            evidence = HarborCatalog(args.harbor)
        except ValueError as error:
            parser.error(str(error))
    elif args.example:
        # Never serve a redirected live catalog through the public demo.
        if any(path.resolve() != path for path in (
            EXAMPLE_ROOT, EXAMPLE_ROOT.parent / "delegation/jobs"
        )):
            parser.error("The public example requires the bundled directories without aliases")
        evidence = Evidence(EXAMPLE_ROOT, archived_example=True)
    else:
        evidence = Evidence()
    port = args.port if args.port is not None else (0 if args.example or args.harbor or args.harbor_registry else 8765)
    if not 0 <= port <= 65535:
        parser.error("--port must be between 0 and 65535")
    try:
        server = Viewer(("127.0.0.1", port), Handler)
    except OSError as error:
        if error.errno == errno.EADDRINUSE:
            parser.exit(1, f"Loopback port {port} is already in use. Use --port 0 for an available port.\n")
        raise
    try:
        server.evidence = evidence
        server.harbor_registry = registry
        server.public_example = args.example
        # Keep source selection and credentials per listener. Only the bundled
        # example can run without a password, even on an ephemeral port.
        session = nullcontext() if args.example else access.password_file(server.server_port)
        with session as credentials:
            if credentials is not None:
                path, server.expected = credentials
                print(f"User lab · password file: {path}", flush=True)
            print(
                f"Local Harness Lab Observatory: http://127.0.0.1:{server.server_port}", flush=True
            )
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
