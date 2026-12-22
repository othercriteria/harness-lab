"""Compare Harbor chat request captures and scoped llama.cpp sampler logs."""

import json
import math
import os
import re
from contextlib import contextmanager
from itertools import groupby

from worker_profile import CLIENTS, SAMPLING_KEYS, registered_profile, worker_sampling_policy


def sampler_blocks(lines):
    """Only trust slot diagnostics, never GGUF metadata or startup defaults."""
    block = None
    for line in lines:
        if re.search(
            rb"\bslot launch_slot_:\s+id +\d+ \| task -?\d+ \| sampler params:\s*$",
            line,
        ):
            if block is not None:
                yield block
            block = {}
        elif block is not None:
            if not line.startswith(b"\t") or not line.endswith(b"\n"):
                yield block
                block = None
                continue
            for item in line.strip().split(b", "):
                key, _, raw = item.partition(b" = ")
                key = (
                    "temperature" if key == b"temp" else key.decode("ascii", "replace")
                )
                if key in SAMPLING_KEYS and re.fullmatch(rb"-?\d+(?:\.\d+)?", raw):
                    value = float(raw)
                    if math.isfinite(value):
                        block[key] = int(value) if key == "top_k" else value
    if block is not None:
        yield block


def backend_evidence(log, start):
    if log is None or not log.is_file():
        return {"blocks": None, "source": "unknown", "common_values": {}}, {}
    with log.open("rb") as stream:
        stream.seek(start)
        blocks = list(sampler_blocks(stream))
        end = stream.tell()
    # No per-request IDs shared with the client. Use only values that agree
    # across *all* slots in this client's interval, even after cancellation.
    common = {
        key: value
        for key, value in (blocks[0] if blocks else {}).items()
        if all(block.get(key) == value for block in blocks)
    }
    return {
        "source": f"sessions/{log.parent.name}/server.log",
        "byte_range": [start, end],
        "blocks": len(blocks),
        "common_values": common,
    }, common


def capture(path):
    try:
        data = json.loads(path.read_bytes())
        if isinstance(data, dict) and isinstance(data.get("messages"), list):
            return {
                key: data[key]
                for key in sorted(SAMPLING_KEYS | {"seed"})
                if key in data
            }
    except (OSError, ValueError):
        pass
    return None


def request_group(sent, observed):
    if sent is None:
        return {"requested": "unknown", "inherited": "unknown"}
    return {
        "requested": sent,
        "inherited": {k: v for k, v in observed.items() if k not in sent},
        "effective_unknown": sorted(SAMPLING_KEYS - observed.keys()),
    }


def receipt(root, name, runner, profile, registered, log=None, start=0):
    trial = root / "trials" / name
    warm = root / "warm" / name
    backend, common = backend_evidence(log, start)
    result = {
        "schema": "harbor-sampling-v1",
        "runner": runner,
        "profile": profile,
        "registered": registered,
        "backend": backend,
    }
    if runner == "terminus-2":
        # LiteLLM may transform or drop options. Its configuration is not
        # evidence of a scored wire request, even with uniform slot logs.
        path = trial / "warmup.json"
        try:
            warmup = json.loads(path.read_bytes())
        except (OSError, ValueError):
            warmup = {}
        sent = warmup.get("sampling")
        result["warmup"] = request_group(
            {**sent, "seed": warmup["seed"]} if sent else None, {}
        )
        result["scored"] = [request_group(None, {})]
        return result

    if runner == "worker":
        result["policy"] = worker_sampling_policy(profile)
        first = warm / "warmup.request.json"
        suffix = ".request.json"
    else:
        first = warm / "request-001.json"
        suffix = ".json"
    directory = trial / "agent" / runner
    paths = sorted(
        p
        for p in directory.glob(f"request-*{suffix}")
        if p.name.removeprefix("request-").removesuffix(suffix).isdecimal()
    )
    warm_request = capture(first)
    scored = [capture(path) for path in paths]
    matched = (
        warm_request is not None
        and None not in scored
        and all(p.name == f"request-{i:03d}{suffix}" for i, p in enumerate(paths, 1))
        and len(scored) + 1 == backend["blocks"]
    )
    backend["counts_match"] = matched
    observed = common if matched else {}
    result["warmup"] = request_group(warm_request, observed)
    # Compact normal runs, but preserve every change, including a missing capture.
    result["scored"] = []
    for sent, group in groupby(
        zip(paths, scored, strict=True), key=lambda pair: pair[1]
    ):
        files = [path.name for path, _ in group]
        result["scored"].append(
            {
                "first": files[0],
                "last": files[-1],
                "count": len(files),
                **request_group(sent, observed),
            }
        )
    return result


@contextmanager
def record_sampling(root, name, runner, profile):
    if runner not in ("worker", "pi", "mini", "terminus-2", *CLIENTS):
        yield
        return
    registered = registered_profile(profile)["sampling"]
    label = os.environ.get("HARNESS_LAB_HARBOR_SESSION")
    log = root / "sessions" / label / "server.log" if label else None
    start = log.stat().st_size if log and log.is_file() else 0
    trial = root / "trials" / name
    try:
        yield
    finally:
        if trial.is_dir():
            data = receipt(root, name, runner, profile, registered, log, start)
            with (trial / "sampling.json").open("x") as out:
                json.dump(data, out, indent=2)
                out.write("\n")
