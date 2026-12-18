"""Read Harbor's outer results and reuse Observatory's native Worker trace reader."""

import hashlib
import json
import re
import struct
from collections import Counter
from datetime import datetime
from pathlib import Path

from harness_lab.observatory.server import NAME, Evidence, RunCatalog

# Recorded aliases of the four local artifacts admitted to the Harbor panel.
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
    if summary.get("host_guard") or summary.get("result_recorded"):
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
        ("limit", "limit stop"),
        ("harness", "harness stop"),
        ("error", "trial error"),
    ):
        if count := stops[kind]:
            parts.append(f"{count} {label}{'s' if count != 1 else ''}")
    return " · ".join(parts)


def context_limited_reply(report, limit, usage):
    """Require a strict cut below the already budgeted request, not a tie."""
    if not isinstance(report, dict) or not isinstance(usage, dict):
        return False
    # Worker applies the remaining total, per-call and optional checkpoint
    # ceilings before recording requested_completion_tokens.
    requested = report.get("requested_completion_tokens")
    capacity = report.get("capacity_tokens")
    safety = report.get("safety_tokens")
    prompt = report.get("input_tokens_after")
    if any(
        type(n) is not int or n < 0
        for n in (
            requested,
            capacity,
            safety,
            prompt,
            limit,
            report.get("effective_completion_tokens"),
            report.get("available_completion_tokens"),
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
        )
    ):
        return False
    return (
        0 < limit < requested
        and capacity - safety - prompt == limit
        and report["effective_completion_tokens"]
        == report["available_completion_tokens"]
        == limit
        and usage["prompt_tokens"] == prompt
        and usage["completion_tokens"] == limit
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


class HarborSource(Evidence):
    def format_stop(self, root, outcome):
        fallback = "harness", "format retries exhausted"
        config = self.read(root / "effective-config.json")
        agent = config.get("agent") if isinstance(config, dict) else None
        retries = (
            agent.get("max_consecutive_format_errors")
            if isinstance(agent, dict)
            else None
        )
        end = outcome.get("calls")
        # Bound the catalog read even if the archived configuration is broken.
        if (
            type(end) is not int
            or type(retries) is not int
            or not 2 <= retries <= min(end, 8)
        ):
            return fallback
        caps = []
        cuts = 0
        for number in range(end - retries + 1, end + 1):
            request = root / f"request-{number:03d}"
            path = request.with_suffix(".response.bin")
            if not path.exists():
                cut = self.read(request.with_suffix(".repetition.json"))
                if (
                    isinstance(cut, dict)
                    and cut.get("event") == "reasoning_repetition_interrupted"
                ):
                    cuts += 1
                    continue
                return fallback
            response = self.read(path)
            choices = response.get("choices") if isinstance(response, dict) else None
            if not (
                isinstance(choices, list)
                and len(choices) == 1
                and isinstance(choices[0], dict)
                and choices[0].get("finish_reason") == "length"
            ):
                return fallback
            payload = self.read(request.with_suffix(".request.json"))
            if context_limited_reply(
                self.read(root / f"context-{number:03d}.json"),
                payload.get("max_tokens") if isinstance(payload, dict) else None,
                response.get("usage"),
            ):
                caps.append(payload["max_tokens"])
        if cuts == retries:
            return "harness", "reasoning loop interruptions exhausted retries"
        if cuts:
            return fallback
        if len(caps) == retries:
            return "limit", "reply context caps " + " → ".join(map(str, caps))
        return "harness", "repeated reply length stops"

    def trial_stop(self, root, runner, error, outcome):
        """Classify a terminal receipt without inferring a limit from elapsed time."""
        error_type = (error or {}).get("type")
        if error_type in {"AgentTimeoutError", "VerifierTimeoutError"}:
            phase = "agent" if error_type == "AgentTimeoutError" else "verifier"
            return "limit", f"{phase} deadline reached"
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
        if isinstance(reason, str):
            if re.fullmatch(r"Model request limit reached \(\d+/\d+\)", reason):
                return "limit", reason.lower()
            labels = {
                "Completion-token budget exhausted": "generated-token limit reached",
                "Tool-call budget exhausted": "tool-call limit reached",
                "Whole-stage wall deadline expired": "agent deadline reached",
                "Agent wall budget exhausted": "agent deadline reached",
                "No context headroom after observation policy": "context limit reached",
            }
            if reason in labels:
                return "limit", labels[reason]
        if status in {"BudgetExceeded", "LimitsExceeded"}:
            return "limit", "Worker limit reached"
        if status == "RepeatedFormatError":
            return self.format_stop(root, outcome)
        return fallback

    def pi_stop(self, root):
        # The pi adapter propagates a process exit, which can also be a crash.
        log = self.tail(root / "pi-runner.log", 1024)
        if log.rstrip().splitlines()[-1:] != [
            "RuntimeError: pi stopped without a clean final assistant message"
        ]:
            return "error", "trial error"
        # The normal bounded reader skips large or incomplete ATIF files.
        trajectory = self.read(root / "trajectory.json")
        steps = trajectory.get("steps") if isinstance(trajectory, dict) else None
        last = steps[-1] if isinstance(steps, list) and steps else None
        if isinstance(last, dict) and last.get("source") == "agent":
            extra = last.get("extra")
            if isinstance(extra, dict) and extra.get("stop_reason") == "length":
                return "limit", "response length limit reached"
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

    def trace_summary(self, root, *, include_evidence=True):
        trial = root.parent if root.name == "agent" else root.parents[1]
        result = self.read(trial / "result.json") or {}
        outcome = self.read(root / "outcome.json") or {}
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
            return {}
        failed_exports = []
        if include_evidence and outcome.get("maintainer_stop"):
            manifest = self.read(self.child(trial, "artifacts") / "manifest.json")
            if isinstance(manifest, list):
                failed_exports = [
                    item["source"] for item in manifest
                    if isinstance(item, dict) and item.get("status") == "failed"
                    and isinstance(item.get("source"), str)
                ]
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
            "host_guard": guard,
            "failed_exports": failed_exports,
            "maintainer_stop": outcome.get("maintainer_stop"),
            "upstream_reward": (result.get("verifier_result") or {})
            .get("rewards", {})
            .get("reward"),
            "reward_valid": result.get("reward_valid"),
            "ctrf_summary": ctrf,
            "pytest_cases": cases,
            "pytest_crash": crash,
            "agent_outcome": outcome,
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

    def native_trace(self, root, start, runner):
        if start is not None and (type(start) is not int or not 0 <= start <= 10**9):
            raise ValueError("Invalid trajectory offset")
        raw, clipped = self.text(root / "trajectory.json", 16 * 1024 * 1024)
        note = None
        steps = []
        if clipped:
            note = "Native trajectory exceeds the 16 MiB viewer limit."
        elif raw:
            try:
                candidates = json.loads(raw)["steps"]
                if not isinstance(candidates, list) or not all(
                    isinstance(step, dict) for step in candidates
                ):
                    raise ValueError("Invalid trajectory steps")
                steps = candidates
            except (KeyError, ValueError, TypeError):
                note = "Native trajectory could not be read."
        else:
            note = None
        summary = self.trace_summary(root)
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
        if (
            root.name != "worker"
            or (
                (summary.get("agent_error") or {}).get("type") != "AgentTimeoutError"
                and (summary.get("maintainer_stop") or {}).get("unfinished_request") != event
            )
            or not re.fullmatch(r"request-[0-9]+", event)
        ):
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
            return super().interrupted_reasoning(run, trial, event)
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
                "agent_finished_at": summary["agent_finished_at"],
            }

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
            if event.get("finish") == "length" and context_limited_reply(
                event.get("context"), event.get("limit"), event.get("usage")
            ):
                event["context_limited_reply"] = True
            if event["kind"] == "tool":
                if event.get("tool_name") == "view_image":
                    meta = preview_metadata(event["id"], event.get("result"))
                    if meta:
                        event["snapshots"] = [meta]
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
            elif event["state"] == "attempt deadline reached" and self.partial_stream(
                root, event["id"], summary
            ):
                event["interrupted_reasoning"] = "deadline"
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
                    "whole_trial_seconds": summary.get("whole_trial_seconds"),
                    "seconds": summary.get("agent_seconds"),
                    "verifier_seconds": summary.get("verifier_seconds"),
                }
            )
        return {
            "name": name,
            "kind": "harbor",
            "model": ", ".join(sorted(models)),
            "protocol": "Harbor",
            "trials": trials,
            "state": campaign_state(trials),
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
