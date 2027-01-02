"""Read Harbor's outer results and reuse Observatory's native Worker trace reader."""

import hashlib
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from harness_lab.observatory import benchmark, pi
from harness_lab.observatory.exports import CLIMATE, export_review
from harness_lab.observatory.harbor_session import startup_exit
from harness_lab.observatory.server import (
    NAME,
    Evidence,
    RunCatalog,
    preview_metadata,
)
from harness_lab.observatory.stops import format_stop, limit_reason
from harness_lab.observatory.terminus import terminus_cost

CLIENT_LABELS = {
    "oc1": "OpenCode 1 (Lab)",
    "oc2": "OpenCode 2 (Lab)",
    "rlm": "DSPy RLM (Lab)",
}

# Recorded aliases of local artifacts admitted to the Harbor panel.
# A LiteLLM provider prefix selects a client transport in these trials.
MODEL_LABELS = {
    "gpt-oss-120b-mxfp4": "gpt-oss-120b · MXFP4",
    "inkling2-mini-iq4nl": "Inkling 2 Mini · IQ4_NL",
    "qwen38-27b-ranalayout-q4": "Qwen3.8-27B · Q4_K_M · RANA layout",
    "qwen38-flash-next": "Qwen3.8-Flash-Next · IQ4_NL",
}


def seconds(phase):
    if phase and phase.get("started_at") and phase.get("finished_at"):
        return (
            datetime.fromisoformat(phase["finished_at"])
            - datetime.fromisoformat(phase["started_at"])
        ).total_seconds()
    return None


def reward_status(summary):
    if summary.get("reward_valid") is False:
        return "invalid"
    if summary.get("upstream_reward") is not None:
        return "valid" if summary.get("reward_valid") is True else "unconfirmed"
    if summary.get("host_guard") or summary.get("result_recorded") or summary.get("startup_exit"):
        return "missing"
    return "pending"


def pytest_crash(transcript):
    """Report a shell diagnostic about pytest itself, never infer one from reward."""
    last = transcript.rstrip().rsplit("\n", 1)[-1]
    match = re.fullmatch(
        r"/tests/test\.sh: line [0-9]+:\s+[0-9]+ (Segmentation fault|Aborted|Bus error)"
        r"(?: +\(core dumped\))? +(?:/usr/local/bin/)?python(?:3(?:\.13)?)? -m pytest(?: .*)?",
        last,
    )
    return match[1] if match else None


def pytest_cases(transcript):
    """Count only complete, reconciled pass/fail reports from our pytest -rA runs."""
    lines = transcript.rstrip().splitlines()
    headings = [
        i
        for i, line in enumerate(lines)
        if line.strip("= ") == "short test summary info"
    ]
    if len(headings) != 1 or headings[0] + 2 >= len(lines):
        return None
    collection = re.findall(
        r"^(?:collecting \.\.\. )?collected (\d{1,9}) items?"
        r"(?: / (\d{1,9}) deselected / (\d{1,9}) selected)?$",
        "\n".join(lines[: headings[0]]),
        re.MULTILINE,
    )
    if len(collection) != 1:
        return None
    collected, deselected, selected = collection[0]
    footer = re.fullmatch(
        r"=+ (.+) in \d+(?:\.\d+)?s(?: \(\d+:\d\d:\d\d\))? =+", lines[-1]
    )
    if not footer:
        return None
    counts = {}
    for field in footer[1].split(", "):
        match = re.fullmatch(r"(\d{1,9}) (passed|failed|deselected|warnings?)", field)
        if not match or match[2] in counts:
            return None
        counts[match[2]] = int(match[1])
    # Counting the per-case rows also rules out abbreviated and partial summaries.
    rows = Counter()
    for line in lines[headings[0] + 1 : -1]:
        status, _, case = line.partition(" ")
        if status not in ("PASSED", "FAILED") or not case:
            return None
        rows[status] += 1
    passed, failed = counts.get("passed", 0), counts.get("failed", 0)
    total = passed + failed
    omitted = int(deselected or 0)
    if (
        not total
        or rows["PASSED"] != passed
        or rows["FAILED"] != failed
        or total != int(selected or collected)
        or counts.get("deselected", 0) != omitted
        or total + omitted != int(collected)
    ):
        return None
    return {"total": total, "passed": passed, "failed": failed, "deselected": omitted}


def campaign_state(trials):
    if not trials:
        return "No observed attempts"
    statuses = Counter(t["reward_status"] for t in trials)
    rewards = Counter(t["reward"] for t in trials if t["reward_status"] == "valid")
    parts = [f"{len(trials)} attempt{'s' if len(trials) != 1 else ''}"]
    parts.extend(
        f"{count} with reward {value:g}"
        for value, count in sorted(rewards.items(), reverse=True)
    )
    for key, label in (
        ("pending", "awaiting result"),
        ("invalid", "with invalid reward"),
        ("missing", "without reward"),
        ("unconfirmed", "with unconfirmed reward"),
    ):
        if statuses[key]:
            parts.append(f"{statuses[key]} {label}")
    stops = Counter(t["stop_kind"] for t in trials)
    for kind, label in (
        ("maintainer", "Maintainer stop"),
        ("guard", "host guard stop"),
        ("startup", "client startup failure"),
        ("limit", "limit stop"),
        ("harness", "harness stop"),
        ("error", "trial error"),
    ):
        if count := stops[kind]:
            parts.append(f"{count} {label}{'s' if count != 1 else ''}")
    return " · ".join(parts)


class HarborSource(Evidence):
    def trial_stop(self, root, runner, error, outcome):
        """Classify a terminal receipt without inferring a limit from elapsed time."""
        error_type = (error or {}).get("type")
        if error_type in {"AgentTimeoutError", "VerifierTimeoutError"}:
            phase = "agent" if error_type == "AgentTimeoutError" else "verifier"
            return "limit", f"{phase} deadline reached"
        if runner in CLIENT_LABELS.values() and error_type == "RuntimeError":
            match = re.fullmatch(r"Client model response rejected \(([45]\d\d)\)", str(error.get("message")))
            if match and match[1] == "400":
                _, detail = self.last_client_error(root)
                if detail.get("type") == "exceed_context_size_error":
                    return "limit", "model context capacity exceeded"
            if match:
                return "error", f"model backend rejected request · HTTP {match[1]}"
        if runner == "mini-SWE-agent (Lab)" and error_type == "RuntimeError":
            message = str(error.get("message") or "")
            if message.startswith("mini stopped without submitting: "):
                kind = "limit" if message.endswith(("LimitsExceeded", "TimeExceeded", "ContextLengthExceeded")) else "harness"
                return kind, message
        if runner == "Terminus-2" and error_type in {
            "ContextLengthExceededError",
            "OutputLengthExceededError",
        }:
            return "limit", str(error.get("message") or error_type)
        if (
            runner == "pi"
            and error_type == "RuntimeError"
            and re.fullmatch(
                r"pi exited [0-9]+; see agent/pi-runner\.log", str(error.get("message"))
            )
        ):
            return self.pi_stop(root)
        # A separate verifier or infrastructure exception takes precedence over
        # a controlled Worker exit. Older wrappers can preserve the only reason.
        fallback = ("error", "trial error") if error else (None, None)
        if runner != "Worker":
            return fallback
        reason = outcome.get("reason")
        status = outcome.get("exit_status")
        if error:
            message = str(error.get("message"))
            if error_type != "RuntimeError" or not message.startswith(
                "Worker stopped: "
            ):
                return fallback
            detail = message.removeprefix("Worker stopped: ")
            reason = reason or detail
            status = status or detail
        if not error and status == "MaintainerStopped":
            return "maintainer", "stopped by Maintainer"
        if label := limit_reason(reason):
            return "limit", label
        if status in {"BudgetExceeded", "LimitsExceeded"}:
            return "limit", "Worker limit reached"
        if status == "RepeatedFormatError":
            config = self.read(root / "effective-config.json")
            agent = config.get("agent") if isinstance(config, dict) else None
            retries = (
                agent.get("max_consecutive_format_errors")
                if isinstance(agent, dict)
                else None
            )
            return format_stop(root, outcome.get("calls"), retries, self.read)
        return fallback

    def pi_stop(self, root):
        # The pi adapter propagates a process exit, which can also be a crash.
        log = self.tail(root / "pi-runner.log", 1024)
        if log.rstrip().splitlines()[-1:] != [
            "RuntimeError: pi stopped without a clean final assistant message"
        ]:
            return "error", "trial error"
        steps, _, _ = self.trajectory(root)
        index = pi.last_message_index(steps)
        if index is not None and pi.stop_reason(steps[index]) == "length":
            return "limit", "response length limit reached"
        if index is not None and index == len(steps) - 1 and pi.stop_reason(steps[index]) == "error":
            # The bridge saves the request before contacting the backend. Never
            # attribute an earlier HTTP failure to a later, unrelated exit.
            folder = self.child(root, "pi")
            last = max(folder.glob("request-[0-9][0-9][0-9].json"), default=None)
            if last and last.is_file() and not last.is_symlink():
                receipt = last.with_suffix(".http-error.json")
                if not receipt.is_symlink() and (reason := pi.rejected_prompt(self.read(receipt))):
                    return "limit", reason
        return "harness", "pi final response incomplete"

    def config_path(self, root):
        # Harbor publishes its lock at trial creation, before external warming.
        config = root / "config.json"
        return config if config.exists() else root / "lock.json"

    def config(self, root):
        config = self.read(self.config_path(root)) or {}
        agent = config.get("agent") or {}
        if (
            agent.get("import_path") == "harbor_worker:Worker"
            and agent.get("kwargs", {}).get("control") is False
        ):
            return {
                **agent,
                "runner": "Worker",
                "task": agent["kwargs"].get("task_key"),
            }
        if agent.get("import_path") == "harbor_clients:Client":
            kwargs = agent.get("kwargs") or {}
            label = CLIENT_LABELS.get(kwargs.get("client"))
            if label and kwargs.get("control") is False:
                return {**agent, "runner": label, "task": kwargs.get("task_key")}
            return None
        if (
            agent.get("import_path") == "harbor_mini:ExternalMini"
            and agent.get("kwargs", {}).get("control") is False
        ):
            return {**agent, "runner": "mini-SWE-agent (Lab)", "task": agent["kwargs"]["task_key"]}
        if agent.get("import_path") == "harbor_pi:ExternalPi":
            return {**agent, "runner": "pi", "task": agent["kwargs"]["task_key"]}
        if agent.get("name") == "terminus-2" or (
            agent.get("import_path")
            in {"terminus_recovery:BoundedTerminus2", "terminus_pacing:PacedTerminus2"}
        ):
            task = config.get("task") or {}
            return {
                **agent,
                "runner": "Terminus-2",
                "task": task.get("name") or Path(task.get("path") or "").name,
            }
        return None

    def trial(self, run, trial):
        root = self.child(self.root, trial)
        config = self.config(root)
        if not config:
            raise ValueError("Not a scored Harbor trial")
        agent = self.child(root, "agent")
        return agent if config["runner"] != "Worker" else self.child(agent, "worker")

    def snapshot(self, run, trial, event, digest):
        # Resolve an issued observation, never a workspace path or a browser URL.
        root = self.trial(run, trial)
        if root.name == "agent" and self.config(root.parent)["runner"] == "pi":
            root = self.child(root, "pi")
            prefix = "image"
        elif root.name == "worker":
            prefix = "tool"
        else:
            raise ValueError("Runner has no image receipts")
        return self.read_snapshot(root, prefix, event, digest)

    def pi_previews(self, agent, events):
        root = self.child(agent, "pi")
        by_call = {}
        for path in root.glob("image-[0-9][0-9][0-9].request.json"):
            if path.is_symlink() or not path.is_file():
                continue
            request = self.read(path)
            if not isinstance(request, dict) or request.get("name") != "view_image":
                continue
            key = request.get("tool_call_id")
            if not isinstance(key, str) or not key:
                continue
            event = path.name.removesuffix(".request.json")
            result = self.read(root / (event + ".result.json"))
            # An ambiguous ID cannot identify the right read.
            by_call[key] = None if key in by_call else preview_metadata(event, result)
        for event in events:
            for call in event["step"].get("tool_calls") or ():
                if isinstance(call, dict) and call.get("function_name") == "read":
                    key = call.get("tool_call_id")
                    if isinstance(key, str) and by_call.get(key):
                        event.setdefault("snapshots", []).append(by_call[key])

    def attempts(self):
        rows = []
        for path in self.root.iterdir():
            if NAME.fullmatch(path.name) and path.is_dir() and not path.is_symlink():
                agent = self.config(path)
                if agent:
                    rows.append((self.config_path(path).stat().st_mtime, path, agent))
        return sorted(rows)

    def prefix_warmup(self, trial_name):
        directory = self.root.parent / "warm"
        if (
            self.root.name != "trials"
            or directory.is_symlink()
            or not directory.is_dir()
        ):
            return None
        warm = Evidence(directory)
        trial = warm.child(directory, trial_name)
        receipt = warm.read(trial / "warmup.json")
        if isinstance(receipt, dict) and isinstance(receipt.get("usage"), dict):
            return {
                "state": "complete",
                "seconds": receipt.get("seconds"),
                "prompt_tokens": receipt["usage"].get("prompt_tokens"),
                "completion_tokens": receipt["usage"].get("completion_tokens"),
            }
        request = trial / "warmup.request.json"
        if not request.is_symlink() and request.is_file():
            return {"state": "requested"}
        return None

    def rlm_ending(self, directory, outcome):
        # DSPy can return a prediction after exhausting its iterations. Read
        # only the final prediction and never guess from the request count.
        tail = self.tail(directory / "client.log", limit=1024 * 1024)
        try:
            prediction = json.loads(tail.rstrip().rsplit("\n", 1)[-1])
            event = prediction["history"]["messages"][-1]
            marker = event["repl_entry"]["__dspy_repl__"]
            if not isinstance(event["solution"], str) or event["solution"] != outcome["final"]:
                return None
        except (KeyError, IndexError, ValueError, TypeError, RecursionError):
            return None
        if marker == "extract_fallback":
            return "extracted"
        if marker == "entry":
            return "submitted"
        return None

    def trace_summary(self, root, *, include_evidence=True):
        trial = root.parent if root.name == "agent" else root.parents[1]
        result = self.read(trial / "result.json") or {}
        outcome_root = root
        if root.name == "agent":
            config = self.config(trial) or {}
            if config.get("runner") == "mini-SWE-agent (Lab)":
                outcome_root = self.child(root, "mini")
            elif config.get("runner") in CLIENT_LABELS.values():
                outcome_root = self.child(root, config["kwargs"]["client"])
        outcome = self.read(outcome_root / "outcome.json") or {}
        ending = None
        if include_evidence and outcome_root.name == "rlm" and outcome:
            ending = self.rlm_ending(outcome_root, outcome)
        handoff = self.read(root / "final-handoff.json") if include_evidence else None
        error = result.get("exception_info") or {}
        guard = self.read(trial / "host-guard.json") if not result else None
        if guard:
            raw, clipped = self.text(trial / "config.json")
            if (
                not isinstance(guard, dict)
                or guard.get("trial") != trial.name
                or not raw or clipped
                or guard.get("config_sha256") != hashlib.sha256(raw.encode()).hexdigest()
            ):
                guard = None
        if not (result or outcome or handoff or guard):
            code = startup_exit(trial)
            return {"startup_exit": code} if code is not None else {}
        exports = {"failed_exports": []}
        if include_evidence:
            contract = self.read(trial / "export-contract.json")
            known = result.get("task_checksum") == CLIMATE["checksum"]
            if contract or known or outcome.get("maintainer_stop"):
                manifest = self.read(self.child(trial, "artifacts") / "manifest.json")
                log, clipped = self.text(trial / "trial.log") if contract or known else ("", False)
                exports.update(export_review(result, manifest, contract, "" if clipped else log))
        ctrf = cases = crash = None
        if include_evidence:
            verifier = self.child(trial, "verifier")
            path = verifier / "ctrf.json"
            report = self.read(path) if path.is_file() else None
            results = report.get("results") if isinstance(report, dict) else None
            if isinstance(results, dict) and isinstance(results.get("summary"), dict):
                ctrf = results["summary"]
            path = verifier / "test-stdout.txt"
            if path.is_file():
                transcript, clipped = self.text(path)
                if transcript and not clipped:
                    cases = pytest_cases(transcript)
                    crash = pytest_crash(transcript)
        trial_error = (
            {"type": error["exception_type"], "message": error.get("exception_message")}
            if error.get("exception_type")
            else None
        )
        return {
            "result_recorded": bool(result),
            **({"result_identity": benchmark.identity(result),
                "environment_seconds": seconds(result.get("environment_setup"))}
               if not include_evidence else {}),
            "host_guard": guard,
            **exports,
            "maintainer_stop": outcome.get("maintainer_stop"),
            "upstream_reward": (result.get("verifier_result") or {})
            .get("rewards", {})
            .get("reward"),
            "reward_valid": result.get("reward_valid"),
            "ctrf_summary": ctrf,
            "pytest_cases": cases,
            "pytest_crash": crash,
            "agent_outcome": outcome,
            "rlm_ending": ending,
            "final_handoff": handoff,
            "agent_seconds": seconds(result.get("agent_execution")),
            "agent_finished_at": (result.get("agent_execution") or {}).get("finished_at"),
            "verifier_seconds": seconds(result.get("verifier")),
            "whole_trial_seconds": seconds(result),
            "trial_error": trial_error,
            "agent_error": trial_error
            if error.get("exception_type") == "AgentTimeoutError"
            else None,
        }

    def trajectory(self, root):
        raw, clipped = self.text(root / "trajectory.json", 16 * 1024 * 1024)
        note = None
        steps = []
        totals = None
        if clipped:
            note = "Native trajectory exceeds the 16 MiB viewer limit."
        elif raw:
            try:
                trajectory = json.loads(raw)
                candidates = trajectory["steps"]
                totals = trajectory.get("final_metrics")
                if not isinstance(candidates, list) or not all(
                    isinstance(step, dict) for step in candidates
                ):
                    raise ValueError("Invalid trajectory steps")
                steps = candidates
            except (KeyError, ValueError, TypeError):
                note = "Native trajectory could not be read."
        return steps, totals, note

    def last_client_error(self, root):
        client = self.config(root.parent)["kwargs"]["client"]
        directory = self.child(root, client)
        last = max(directory.glob("request-[0-9][0-9][0-9].json"), default=None)
        if not last or last.is_symlink():
            return None, {}
        reply = self.read(directory / f"response-{last.stem[-3:]}.bin")
        detail = reply.get("error") if isinstance(reply, dict) else None
        return last.stem, detail if isinstance(detail, dict) else {}

    def client_failure(self, root, error):
        if not str(error.get("message")).startswith("Client model response rejected ("):
            return None
        request, detail = self.last_client_error(root)
        if isinstance(detail.get("message"), str):
            return f"{request} failed outside the recorded steps. {detail['message'][:300]}"
        return None

    def native_trace(self, root, start, runner):
        if start is not None and (type(start) is not int or not 0 <= start <= 10**9):
            raise ValueError("Invalid trajectory offset")
        steps, totals, note = self.trajectory(root)
        summary = self.trace_summary(root)
        if runner in CLIENT_LABELS.values() and summary.get("trial_error"):
            failure = self.client_failure(root, summary["trial_error"])
            if failure:
                note = f"{note} {failure}" if note else failure
        if runner == "Terminus-2" and summary.get("result_recorded"):
            summary["terminus_cost"] = terminus_cost(root.parent, steps, totals)
        if summary.get("startup_exit"):
            note = f"Client exited before Harbor started (return code {summary['startup_exit']}). No grade."
        if not note and not steps:
            note = (
                f"No {runner} trajectory steps were recorded."
                if summary.get("result_recorded")
                else f"Waiting for the first {runner} trajectory step."
            )
        total = len(steps)
        latest = start is None
        first = max(0, total - 80) if latest else min(start, total)
        end = min(first + 80, total)
        events = [
            {"id": f"step-{i + 1}", "kind": "atif", "step": step}
            for i, step in enumerate(steps[first:end], first)
        ]
        if runner == "pi":
            receipt = self.child(root, "pi") / "continuation.json"
            resume = None if receipt.is_symlink() else pi.continuation(steps, self.read(receipt))
            if resume:
                summary["pi_continuation"] = resume
            ending = pi.ending(steps, totals) if summary.get("result_recorded") else None
            if ending:
                summary["pi_ending"] = ending
            for number, event in enumerate(events, first + 1):
                if pi.compaction(event["step"]):
                    event["pi_kind"] = "compaction"
                elif pi.stop_reason(event["step"]) == "length":
                    event["pi_kind"] = "length"
                elif resume and number == resume["prompt_step"]:
                    event["pi_kind"] = "reopen"
                elif ending and ending["step"] == number:
                    event["pi_kind"] = ending["kind"]
            self.pi_previews(root, events)
        return {
            "events": events,
            "trace_note": note,
            "artifacts": [],
            "summary": summary,
            "runner": runner,
            "event_window": {
                "total_events": total,
                "start": first,
                "end": end,
                "limit": 80,
                "latest": latest,
                "older_start": max(0, first - 80) if first else None,
                "newer_start": end if end < total else None,
            },
        }

    @staticmethod
    def partial_stream(root, event, summary):
        if root.name == "worker":
            return Evidence.partial_stream(root, event, summary)
        return None

    def stop_request(self, root, trial):
        info = self.read(root / "maintainer.json")
        if not isinstance(info, dict) or info.get("trial") != trial:
            return None
        attempt = info.get("attempt")
        if not isinstance(attempt, str) or not re.fullmatch("[0-9a-f]{32}", attempt):
            return None
        record = self.read(root / f"maintainer-request-{attempt}.json")
        if isinstance(record, dict) and all(
            record.get(k) == info.get(k) for k in ("attempt", "trial", "started_at")
        ):
            return record
        return None

    def trace(self, run, trial, start=None):
        root = self.trial(run, trial)
        if root.name == "agent":
            return self.native_trace(root, start, self.config(root.parent)["runner"])
        trace = super().trace(run, trial, start)
        cost = trace["cost_breakdown"]
        summary = trace["summary"] or {}
        # A published decision can race with a submission or a deadline. It
        # does not end an in-flight request or establish the reason for exit.
        if not summary.get("maintainer_stop"):
            trace["stop_request"] = self.stop_request(root, trial)
        terminal = self.read(root / "starter-terminal.json") or {}
        if terminal.get("job") and trace["summary"] is not None:
            trace["summary"]["starter_terminal"] = terminal["job"]
        for event in trace["events"]:
            if event["kind"] == "tool":
                # The event records only what the Worker could see at that turn.
                # Cancellation during teardown belongs to the trial summary.
                job = (event.get("result") or {}).get("starter_job") or self.read(
                    root / (event["id"] + ".starter.json")
                )
                if job:
                    event["starter_job"] = job
            stop = summary.get("maintainer_stop") or {}
            if event["id"] == stop.get("unfinished_request") and event.get("request_end"):
                event["state"] = "stopped by Maintainer"
                event["request_end"].update(
                    state=event["state"], reason=stop["reason"],
                    cancellation_accounting=stop.get("accounting"),
                    request_completion_cap=stop.get("request_completion_cap"),
                    executed_tool_calls=0,
                )
                if self.partial_stream(root, event["id"], summary):
                    event["interrupted_reasoning"] = "maintainer"
        if cost:
            finished = summary.get("whole_trial_seconds") is not None
            trace["cost_breakdown"] = {
                **cost,
                "status": "recorded Harbor trial"
                if finished
                else "recorded calls so far",
                "task_seconds": summary.get("whole_trial_seconds"),
                "verification_seconds": summary.get("verifier_seconds"),
                "note": "Task time covers the full Harbor trial, including environment setup, transfer and grading. The agent time is shown separately. Request timers overlap backend timers. Loading and prompt warming precede the trial.",
            }
        return trace

    def run(self, name, details=True):
        trials = []
        models = set()
        plan = benchmark.load(self.root.parent) if self.root.name == "trials" else None
        bindings = {}
        attempts = self.attempts()
        for _, path, agent in attempts:
            w = self.trial(name, path.name)
            summary = self.trace_summary(w, include_evidence=False)
            reward = summary.get("upstream_reward")
            error = summary.get("trial_error")
            score = reward_status(summary)
            stop_kind, stop_label = (
                self.trial_stop(
                    w, agent["runner"], error, summary.get("agent_outcome") or {}
                )
                if summary.get("result_recorded") or summary.get("maintainer_stop")
                else (None, None)
            )
            warmup = (
                self.prefix_warmup(path.name) if agent["runner"] == "Worker" else None
            )
            if summary.get("startup_exit"):
                stop_kind, stop_label = "startup", f"client startup failed (exit {summary['startup_exit']})"
            if summary.get("host_guard"):
                stop_kind, stop_label = "guard", "host guard interrupted"
            if stop_label:
                state = stop_label
                if stop_kind == "maintainer" and score == "pending":
                    state += " · awaiting verifier"
            elif score == "valid":
                state = f"upstream reward {reward:g}"
            elif score == "pending" and warmup and not (path / "config.json").exists():
                state = (
                    "prefix warmup requested · completion unrecorded"
                    if warmup["state"] == "requested"
                    else "prefix warmup complete · awaiting trial start"
                )
            elif score == "pending":
                state = (
                    "awaiting verifier"
                    if summary.get("agent_outcome")
                    else "result pending"
                )
            else:
                state = {
                    "invalid": "invalid upstream reward",
                    "unconfirmed": "reward validity unrecorded",
                    "missing": "result without reward",
                }[score]
            recorded_model = agent["model_name"]
            model = MODEL_LABELS.get(
                recorded_model.removeprefix("openai/"), recorded_model
            )
            models.add(model)
            row = {
                "name": path.name,
                "kind": "harbor",
                "has_trace": w.is_dir(),
                "prefix_warmup": warmup,
                "task": agent["task"],
                "runner": agent["runner"],
                "model": model,
                "state": state,
                "reward": reward,
                "reward_status": score,
                "error_type": error["type"] if error else None,
                "stop_kind": stop_kind,
                "reward_valid": summary.get("reward_valid"),
                "outcome": (summary.get("agent_outcome") or {}).get("exit_status"),
            }
            if plan:
                kwargs = agent.get("kwargs") or {}
                bindings[path.name] = (
                    kwargs.get("worker_profile"),
                    kwargs.get("seed"),
                    summary.get("result_identity"),
                    (path / "result.json").exists(),
                )
            trials.append(row)
            if not details:
                continue
            config = self.read(w / "effective-config.json") or {}
            limits = config.get("limits") or {}
            kwargs = agent.get("kwargs") or {}
            llm = kwargs.get("llm_call_kwargs") or {}
            seed = limits.get("seed", kwargs.get("seed", llm.get("seed")))
            if agent["runner"] == "Terminus-2":
                config = self.read(path / "warmup.json") or {}
                limits = {
                    "agent_wall_seconds": config.get(
                        "agent_wall_seconds", agent.get("override_timeout_sec")
                    ),
                    "context_capacity_tokens": (kwargs.get("model_info") or {}).get(
                        "max_input_tokens"
                    ),
                    "reasoning_budget_tokens": (llm.get("extra_body") or {}).get(
                        "reasoning_budget_tokens"
                    ),
                    "seed": seed,
                }
            if agent["runner"] in CLIENT_LABELS.values():
                limits = {
                    "seed": seed,
                    "agent_wall_seconds": kwargs.get("budget_seconds"),
                    "context_capacity_tokens": kwargs.get("context_capacity_tokens"),
                    "step_limit": kwargs.get("request_limit"),
                    "tool_call_limit": kwargs.get("tool_limit"),
                }
            if agent["runner"] == "mini-SWE-agent (Lab)":
                settings = self.read(self.child(w, "mini") / "settings.json") or {}
                limits = {
                    "seed": seed,
                    "agent_wall_seconds": kwargs.get("budget_seconds"),
                    "context_capacity_tokens": settings.get("context_window", 32768),
                    "step_limit": settings.get("step_limit"),
                    "mini_version": settings.get("version"),
                    "mini_context": (settings.get("context") or {}).get("context_class"),
                    "mini_threshold": (settings.get("context") or {}).get("threshold"),
                }
            if agent["runner"] == "pi":
                limits = {
                    "seed": seed,
                    "agent_wall_seconds": kwargs.get("budget_seconds"),
                    "context_capacity_tokens": 32768,
                    "reasoning_budget_tokens": kwargs.get(
                        "pi_reasoning_tokens",
                        2048
                        if (kwargs.get("worker_profile") or "").startswith("qwen38-")
                        else None,
                    ),
                }
            timing = self.read(path / "timing.json") or {}
            agent_limit = (
                timing.get("agent_limit_seconds")
                or limits.get("agent_wall_seconds")
                or kwargs.get("budget_seconds")
            )
            row.update(
                {
                    "seed": seed,
                    "configuration": {
                        "model": recorded_model,
                        "adapter": agent.get("import_path") or agent.get("name"),
                        "profile": config.get("profile", kwargs.get("worker_profile")),
                        "sampling": self.read(path / "sampling.json"),
                        **(
                            {
                                "pi_keep_recent_tokens": kwargs.get("pi_keep_recent_tokens"),
                                "pi_bash_preview": kwargs.get("pi_bash_preview", False),
                                "pi_skip_final_compaction": kwargs.get("pi_skip_final_compaction", False),
                                "pi_continue_on_length": kwargs.get("pi_continue_on_length", False),
                                "pi_image_hint": kwargs.get("pi_image_hint", False),
                            }
                            if agent["runner"] == "pi" else {}
                        ),
                        **(
                            {key: limits[key] for key in ("mini_version", "mini_context", "mini_threshold")}
                            if agent["runner"] == "mini-SWE-agent (Lab)" else {}
                        ),
                        **({"starter_bash": kwargs["starter_bash"]} if "starter_bash" in kwargs else {}),
                        **{
                            key: limits.get(key)
                            for key in (
                                "seed",
                                "agent_wall_seconds",
                                "context_capacity_tokens",
                                "reasoning_budget_tokens",
                                "step_limit",
                                "tool_call_limit",
                            )
                        },
                    },
                    "boundary": self.read(path / "agent-boundary.json"),
                    "agent_limit_seconds": agent_limit,
                    "verifier_limit_seconds": timing.get("verifier_limit_seconds"),
                    "environment_seconds": summary.get("environment_seconds"),
                    "monotonic_trial_seconds": timing.get("run_monotonic_seconds"),
                    "whole_trial_seconds": summary.get("whole_trial_seconds"),
                    "seconds": summary.get("agent_seconds"),
                    "verifier_seconds": summary.get("verifier_seconds"),
                }
            )
        report = None
        if plan:
            observed = {p.name for p in self.root.iterdir() if p.name.startswith("h79-") and NAME.fullmatch(p.name)}
            report = benchmark.project(plan, trials, bindings, observed, self.root if details else None)
        return {
            **({"benchmark": report} if details and report else {}),
            "name": name,
            "kind": "harbor",
            "model": ", ".join(sorted(models)),
            "protocol": "Harbor",
            "trials": trials,
            "state": benchmark.caption(report) if report else campaign_state(trials),
            "source": str(self.root),
            "modified": attempts[-1][0] if attempts else None,
            "config": {
                "source": "Harbor trial configuration and available runner receipts"
            },
            "lifecycle": {},
        }


class HarborCatalog(RunCatalog):
    def __init__(self, directories):
        roots = sorted({directory.resolve() for directory in directories})
        widths = {}
        for root in roots:
            trials = root / "trials"
            if not trials.is_dir() or trials.is_symlink():
                raise ValueError("Harbor experiment requires a trials directory")
            # Start nested sources at their outermost registered parent.
            outer = next((p for p in roots if root.is_relative_to(p)), root)
            widths[root] = 1 + len(root.relative_to(outer).parts)
        while True:
            names = {p: "/".join(p.parts[-width:]) for p, width in widths.items()}
            counts = Counter(names.values())
            collisions = [p for p, name in names.items() if counts[name] > 1]
            if not collisions:
                break
            for p in collisions:
                if widths[p] < len(p.parts) - 1:
                    widths[p] += 1
        self.sources = {}
        for root, name in names.items():
            if not all(NAME.fullmatch(part) for part in name.split("/")):
                raise ValueError(
                    "Harbor experiment roots need valid identifier components"
                )
            self.sources[name] = HarborSource(root / "trials")
        leaves = Counter(p.name for p in roots)
        self.aliases = {
            p.name: name for p, name in names.items() if leaves[p.name] == 1
        }

    def run_index(self):
        return [
            (name, max((row[0] for row in source.attempts()), default=0))
            for name, source in self.sources.items()
        ]

    def run(self, run, details=True):
        run = self.aliases.get(run, run)
        return self.sources[run].run(run, details)

    def trace(self, run, trial, start=None):
        return self.sources[self.aliases.get(run, run)].trace(run, trial, start)

    def interrupted_reasoning(self, run, trial, event):
        return self.sources[self.aliases.get(run, run)].interrupted_reasoning(
            run, trial, event
        )

    def snapshot(self, run, trial, event, digest):
        return self.sources[self.aliases.get(run, run)].snapshot(
            run, trial, event, digest
        )

    def artifact(self, run, trial, name):
        return self.sources[self.aliases.get(run, run)].artifact(run, trial, name)
