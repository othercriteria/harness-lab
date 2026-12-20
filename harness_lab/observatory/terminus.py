"""Reconcile native Terminus-2 usage with one owned llama.cpp client interval."""

import json
import re
from dataclasses import dataclass

from harness_lab.observatory.costs import number
from harness_lab.observatory.server import NAME

# Only the selected trace pays this cost. Never search a whole session for a match.
MAX_RECEIPT = 256 * 1024
MAX_INTERVAL = 4 * 1024 * 1024
MAX_CALLS = 512


class Unresolved(Exception):
    """Only fixed explanations, never log excerpts, go to the browser."""


def require(condition, reason):
    if not condition:
        raise Unresolved(reason)


def count(value):
    require(type(value) is int and 0 <= value < 2**53, "Invalid count in receipt.")
    return value


def read(path):
    require(not path.is_symlink() and path.is_file(), "Missing or unsafe receipt.")
    with path.open("rb") as stream:
        data = stream.read(MAX_RECEIPT + 1)
    require(len(data) <= MAX_RECEIPT, "Receipt exceeds viewer limit.")
    return data


def receipt(path):
    return json.loads(read(path))


def interval(trial):
    sampling = receipt(trial / "sampling.json")
    backend = sampling["backend"]
    label = backend["source"].removeprefix("sessions/").removesuffix("/server.log")
    sessions = trial.parent.parent / "sessions"
    require(
        sampling["schema"] == "harbor-sampling-v1"
        and sampling["runner"] == "terminus-2"
        and trial.parent.name == "trials"
        and NAME.fullmatch(label)
        and backend["source"] == f"sessions/{label}/server.log"
        and trial.name.endswith("-" + label)
        and not sessions.is_symlink()
        and not (sessions / label).is_symlink(),
        "No owned server interval.",
    )
    session = sessions / label
    launch = receipt(session / "launch.json")
    argv = launch["argv"]
    owner = receipt(session / "ready.json")["owner"]
    require(
        launch["profile"] == sampling["profile"]
        and isinstance(argv, list)
        and all(
            isinstance(arg, str) and not arg.startswith(("-np", "--parallel="))
            for arg in argv
        )
        and argv.count("--parallel") == argv.count("--port") == 1
        and argv[argv.index("--parallel") + 1] == "1"
        and isinstance(owner["listener_inodes"], list)
        and owner["listener_inodes"]
        and count(owner["identity"]["pid"]) > 0
        and argv[argv.index("--port") + 1] == str(count(owner["port"]))
        and count(receipt(session / f"{trial.name}.client-time.json")["returncode"])
        == 0,
        "Could not verify a completed client on an owned single-slot server.",
    )
    start, end = backend["byte_range"]
    blocks = count(backend["blocks"])
    log = session / "server.log"
    require(
        type(start) is int
        and type(end) is int
        and 0 <= start < end
        and end - start <= MAX_INTERVAL
        and 2 <= blocks <= MAX_CALLS
        and not log.is_symlink()
        and log.is_file()
        and end <= log.stat().st_size,
        "Missing, unsafe or out-of-bounds server interval.",
    )
    with log.open("rb") as stream:
        if start:
            stream.seek(start - 1)
            require(stream.read(1) == b"\n", "Partial first server line.")
        data = stream.read(end - start)
    require(len(data) == end - start and data.endswith(b"\n"), "Partial server log.")
    return data, blocks


@dataclass(frozen=True)
class Generation:
    tokens: tuple[int, int]
    decode_ms: float
    truncated: bool


def generations(data, blocks):
    """Fail closed on partial lifecycles, including cancellation after decoding."""
    bad = "Incomplete or inconsistent server diagnostics."
    require(
        not re.search(rb"cancel|disconnect|aborted| E ", data, re.I),
        "Server reported an error or cancellation.",
    )
    calls = []
    task = None
    last = -1
    prompt = timing = None
    streams = samplers = 0
    for line in data.splitlines():
        if b"server_strea:" in line:
            require(task is None and streams == len(calls), bad)
            streams += 1
        if b"slot " not in line:
            continue
        header = re.search(rb"\bslot +\S+: id +(\d+) \| task (-?\d+) \| +(.*)", line)
        if not header:
            continue
        slot, identifier, message = header.groups()
        require(slot == b"0", bad)
        if message.startswith(b"sampler params:"):
            require(task is None and streams == samplers + 1, bad)
            samplers += 1
        elif message.startswith(b"processing task,"):
            require(
                task is None
                and int(identifier) > last
                and len(calls) < blocks
                and samplers == len(calls) + 1
                and message == b"processing task, is_child = 0",
                bad,
            )
            task = identifier
        elif message.startswith(b"new prompt,"):
            require(task == identifier and prompt is None, bad)
            fields = re.fullmatch(
                rb"new prompt, n_ctx_slot = (\d+), n_keep = -?\d+, task\.n_tokens = (\d+)",
                message,
            )
            if not fields:
                raise Unresolved(bad)
            prompt = int(fields[2]), int(fields[1])
        elif message.startswith(b"eval time"):
            require(task == identifier and prompt and timing is None, bad)
            match = re.match(
                rb"eval time = +([0-9]{1,10}\.\d+) ms / +(\d+) tokens\b", message
            )
            if not match:
                raise Unresolved(bad)
            timing = int(match[2]), float(match[1])
        elif message.startswith(b"stop processing:"):
            if task != identifier or not prompt or not timing:
                raise Unresolved(bad)
            size, ctx = prompt
            output, ms = timing
            release = re.fullmatch(
                rb"stop processing: n_tokens = (\d+), truncated = ([01])", message
            )
            if not release:
                raise Unresolved(bad)
            require(
                0 < size < size + output <= ctx < 2**32
                and int(release[1]) == size + output - 1,
                bad,
            )
            calls.append(Generation((size, output), ms, release[2] == b"1"))
            require(not calls[-1].truncated or size + output == ctx, bad)
            last = int(identifier)
            task = prompt = timing = None
    require(task is None and len(calls) == samplers == streams == blocks, bad)
    return calls


def usage(metrics):
    return count(metrics["prompt_tokens"]), count(metrics["completion_tokens"])


def reconcile(trial, steps, totals, result):
    agent = result["agent_result"]
    metadata = agent["metadata"]
    pairs = [usage(step["metrics"]) for step in steps if step["source"] == "agent"]
    timings = metadata["api_request_times_msec"]
    require(
        result["trial_name"] == trial.name
        and result["exception_info"] is None
        and result["finished_at"]
        and pairs
        and count(metadata["summarization_count"]) == 0
        and isinstance(timings, list)
        and len(timings) == count(metadata["n_episodes"]) == len(pairs)
        and all(number(ms) is not None for ms in timings)
        and sum(p for p, _ in pairs)
        == count(totals["total_prompt_tokens"])
        == count(agent["n_input_tokens"])
        and sum(n for _, n in pairs)
        == count(totals["total_completion_tokens"])
        == count(agent["n_output_tokens"]),
        "Trial failed or native usage does not reconcile.",
    )
    warm = usage(receipt(trial / "warmup.json")["usage"])
    calls = generations(*interval(trial))
    require(
        warm[1] == 1 and calls[0].tokens == warm and not calls[0].truncated,
        "Warmup could not be isolated.",
    )
    scored = calls[1:]
    warnings = len(
        re.findall(rb"^Output length exceeded:", read(trial / "trial.log"), re.M)
    )
    # There are no shared request IDs. Allow exactly one missing call only
    # when both sides attest truncation and the controller subsequently
    # recovered. Never allocate an unexplained residual by subtraction.
    truncated = [call for call in scored if call.truncated]
    require(
        len(truncated) == warnings <= 1
        and [call.tokens for call in scored if not call.truncated] == pairs
        and (
            not truncated
            or (truncated[0].tokens not in pairs and not scored[-1].truncated)
        ),
        "No unique match between server generations and native steps.",
    )
    return {
        "status": "unrepresented" if truncated else "matched",
        "server_generations": len(scored),
        "server_tokens": sum(call.tokens[1] for call in scored),
        "extra_tokens": truncated[0].tokens[1] if truncated else 0,
        "extra_decode_seconds": truncated[0].decode_ms / 1000 if truncated else 0,
    }


def terminus_cost(trial, steps, totals):
    usage_report = {}
    try:
        result = receipt(trial / "result.json")
        agent = result["agent_result"]
        usage_report["harbor_tokens"] = count(agent["n_output_tokens"])
        usage_report["harbor_episodes"] = count(agent["metadata"]["n_episodes"])
        return {**usage_report, **reconcile(trial, steps, totals, result)}
    except Unresolved as error:
        return {**usage_report, "status": "unknown", "reason": str(error)}
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        return {
            **usage_report,
            "status": "unknown",
            "reason": "Incomplete or unsupported receipts.",
        }
