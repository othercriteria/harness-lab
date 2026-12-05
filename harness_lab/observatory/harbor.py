"""Read Harbor's outer results and reuse Observatory's native Worker trace reader."""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from harness_lab.observatory.server import NAME, Evidence, RunCatalog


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
    return "missing" if summary.get("result_recorded") else "pending"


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
    errors = sum(t["error_type"] is not None for t in trials)
    if errors:
        parts.append(f"{errors} trial error{'s' if errors != 1 else ''}")
    return " · ".join(parts)


class HarborSource(Evidence):
    def config(self, root):
        config = self.read(root / "config.json") or {}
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
        if agent.get("name") == "terminus-2":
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

    def attempts(self):
        rows = []
        for path in self.root.iterdir():
            if NAME.fullmatch(path.name) and path.is_dir() and not path.is_symlink():
                agent = self.config(path)
                if agent:
                    rows.append(((path / "config.json").stat().st_mtime, path, agent))
        return sorted(rows)

    def trace_summary(self, root, *, include_evidence=True):
        trial = root.parent if root.name == "agent" else root.parents[1]
        result = self.read(trial / "result.json") or {}
        outcome = self.read(root / "outcome.json") or {}
        handoff = self.read(root / "final-handoff.json") if include_evidence else None
        checks = (
            (self.read(trial / "verifier/ctrf.json") or {}) if include_evidence else {}
        )
        error = result.get("exception_info") or {}
        if not (result or outcome or handoff):
            return {}
        trial_error = (
            {"type": error["exception_type"], "message": error.get("exception_message")}
            if error.get("exception_type")
            else None
        )
        return {
            "result_recorded": bool(result),
            "upstream_reward": (result.get("verifier_result") or {})
            .get("rewards", {})
            .get("reward"),
            "reward_valid": result.get("reward_valid"),
            "upstream_checks": checks.get("results", {}).get("summary"),
            "agent_outcome": outcome,
            "final_handoff": handoff,
            "agent_seconds": seconds(result.get("agent_execution")),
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

    def trace(self, run, trial, start=None):
        root = self.trial(run, trial)
        if root.name == "agent":
            return self.native_trace(root, start, self.config(root.parent)["runner"])
        trace = super().trace(run, trial, start)
        cost = trace["cost_breakdown"]
        summary = trace["summary"] or {}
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
            if error:
                state = "stopped with error"
            elif score == "valid":
                state = f"upstream reward {reward:g}"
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
            models.add(agent["model_name"])
            row = {
                "name": path.name,
                "kind": "harbor",
                "has_trace": w.is_dir(),
                "task": agent["task"],
                "runner": agent["runner"],
                "model": agent["model_name"],
                "state": state,
                "reward": reward,
                "reward_status": score,
                "error_type": error["type"] if error else None,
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
                        "model": agent["model_name"],
                        "profile": config.get("profile", kwargs.get("worker_profile")),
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
        self.sources = {}
        for directory in directories:
            directory = directory.resolve()
            if not NAME.fullmatch(directory.name) or directory.name in self.sources:
                raise ValueError(
                    "Harbor experiment roots need distinct valid directory names"
                )
            if (
                not (directory / "trials").is_dir()
                or (directory / "trials").is_symlink()
            ):
                raise ValueError("Harbor experiment requires a trials directory")
            self.sources[directory.name] = HarborSource(directory / "trials")

    def run_index(self):
        return [
            (name, max((row[0] for row in source.attempts()), default=0))
            for name, source in self.sources.items()
        ]

    def run(self, run, details=True):
        return self.sources[run].run(run, details)

    def trace(self, run, trial, start=None):
        return self.sources[run].trace(run, trial, start)

    def interrupted_reasoning(self, run, trial, event):
        return self.sources[run].interrupted_reasoning(run, trial, event)

    def artifact(self, run, trial, name):
        return self.sources[run].artifact(run, trial, name)
