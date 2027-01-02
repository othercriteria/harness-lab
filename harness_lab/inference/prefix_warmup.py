"""Prefill a declared initial prompt with no generation or a one-token stub.

This is an explicit outer control, not a scored trial. Callers must bind the
request to public fixture bytes and the selected recipe before using its cache.
"""

import argparse
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from harness_lab.inference.http import NoRedirect
from harness_lab.runtime.control import cancellation, deadline
from harness_lab.runtime.sandbox import write_json

BYTE_CAP = 4 * 1024 * 1024
TIMEOUT_SECONDS = 120


def _digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def render_evidence(request, rendered):
    """Fingerprint the actual template request and one narrow diagnostic projection."""
    # The scored turn can lower max_tokens after measuring available headroom.
    other = {k: v for k, v in request.items() if k != "max_tokens"}
    evidence = {
        "render_request_sha256": _digest(json.dumps(request)),
        "except_max_tokens_sha256": _digest(json.dumps(other)),
        "prompt_sha256": _digest(rendered),
    }
    masked, count = re.subn(
        r"(?m)^Current date: [0-9]{4}-[0-9]{2}-[0-9]{2}\.$",
        "Current date: <date>.",
        rendered,
    )
    if count == 1:
        evidence["date_masked_sha256"] = _digest(masked)
    return evidence


def verify_scored_prefix(request, receipt, rendered, *, output=None):
    """Fail before generation if the scored public prompt differs from warm-up."""
    initial_request(request)
    scored = render_evidence(request, rendered)
    digest = scored["prompt_sha256"]
    if receipt.get("passed") is True and digest == receipt.get("prompt_sha256"):
        return {"prompt_sha256": digest, "matches_warmup": True}

    if receipt.get("passed") is not True:
        reason = "unsuccessful warm-up"
    elif "render_request_sha256" not in receipt:
        reason = "render changed, historical input unavailable"
    else:
        if scored["render_request_sha256"] == receipt["render_request_sha256"]:
            inputs = "identical request"
        elif scored["except_max_tokens_sha256"] == receipt.get("except_max_tokens_sha256"):
            inputs = "only max_tokens changed in request"
        else:
            inputs = "request inputs changed"
        date_only = (
            "date_masked_sha256" in scored
            and scored["date_masked_sha256"] == receipt.get("date_masked_sha256")
        )
        reason = ("only Current date line changed in render" if date_only else "render changed") + f" ({inputs})"
    if output is not None:
        write_json(output / "prefix-warmup-match.json", {
            "matches_warmup": False,
            "reason": reason,
            "warm": {k: receipt.get(k) for k in scored},
            "scored": scored,
            "private_renders": ["../prefix-warmup/01-apply-template.response.bin", "prefix-match.apply-template.response.json"],
        })
    raise ValueError(f"Scored initial prompt does not match successful warm-up: {reason}. See prefix-warmup-match.json")


def scored_cache_usage(response):
    """Report the actual cache hit; absent telemetry never means warm."""
    usage = response.get("usage", {})
    if not isinstance(usage, dict):
        usage = {}
    total = usage.get("prompt_tokens")
    details = usage.get("prompt_tokens_details")
    cached = details.get("cached_tokens") if isinstance(details, dict) else None
    if cached is None:
        timings = response.get("timings")
        cached = timings.get("cache_n") if isinstance(timings, dict) else None
    if type(total) is not int or type(cached) is not int or not 0 <= cached <= total:
        return {"cache_status": "unmeasured", "observed_cached_tokens": None}
    return {
        "cache_status": "reused" if cached else "cold",
        "observed_cached_tokens": cached,
        "observed_prompt_tokens": total,
        "uncached_prompt_tokens": total - cached,
        "cached_fraction": cached / total if total else 0,
    }


def initial_request(value):
    """Reject solution/history replay; retain the exact template inputs."""
    if not isinstance(value, dict):
        raise ValueError("Warm-up request must be an object")
    messages = value.get("messages")
    if not isinstance(messages, list) or len(messages) != 2:
        raise ValueError(
            "Warm-up requires exactly the initial system and user messages"
        )
    for message, role in zip(messages, ("system", "user"), strict=True):
        if (
            not isinstance(message, dict)
            or set(message) != {"role", "content"}
            or message["role"] != role
            or not isinstance(message["content"], str)
        ):
            raise ValueError("Warm-up cannot contain assistant history or observations")
    if len(json.dumps(value).encode()) > BYTE_CAP:
        raise ValueError("Warm-up request exceeds byte cap")
    return value


def read_request(path):
    """Validate and retain exactly the bytes used for a fixed warm-up."""
    with path.open("rb") as stream:
        raw = stream.read(BYTE_CAP + 1)
    if len(raw) > BYTE_CAP:
        raise ValueError("Warm-up request exceeds byte cap")
    return raw, initial_request(json.loads(raw))


def current_request(inputs, task, protocol, profile, seed):
    """Build a public first turn from the campaign snapshot, without inference."""
    from jinja2 import StrictUndefined, Template

    from harness_lab.context.initial_repository import build_task
    from harness_lab.context.recovery import FreshContext
    from harness_lab.runtime.coding_agent import LocalModel
    from harness_lab.runtime.protocol import (
        ladder_profile,
        load_protocol,
        require_server_context,
        require_task_protocol,
    )
    from harness_lab.runtime.trial import configure_agent

    fixture = inputs / "tasks" / task
    metadata = json.loads((fixture / "task.json").read_bytes())
    config = inputs / "configs"
    limits = load_protocol(protocol, inputs)
    server = ladder_profile(profile, limits, inputs)
    require_server_context(server, limits)
    require_task_protocol(metadata, limits)
    limits["seed"] = seed
    agent = configure_agent(
        json.loads((config / "agent.json").read_bytes()),
        limits,
        protocol,
        task_kind=metadata.get("kind"),
    )
    brief, _ = build_task(fixture, limits.get("initial_repository"))
    messages = [
        {
            "role": role,
            "content": Template(agent[key], undefined=StrictUndefined).render(task=brief),
        }
        for role, key in (("system", "system_template"), ("user", "instance_template"))
    ]
    model = LocalModel(
        "http://127.0.0.1:1", server["artifact"]["id"], server["sampling"], limits, inputs
    )
    if limits.get("fresh_context") is not None:
        from types import SimpleNamespace

        model.fresh_context = FreshContext(
            inputs, limits["fresh_context"],
            SimpleNamespace(structured_finalization=limits.get("structured_finalization", False)),
            model=model,
        )
    payload, _ = model.request_payload(messages, limits["total_completion_token_limit"])
    return initial_request(payload)


def warm(request, post, *, max_generated_tokens=0):
    """Render once, then verify reuse; generated stub text is never executed."""
    if type(max_generated_tokens) is not int or max_generated_tokens not in (0, 1):
        raise ValueError("Warm-up permits only zero or one token per request")
    request = initial_request(request)
    rendered = post("apply-template", request).get("prompt")
    if not isinstance(rendered, str) or not rendered:
        raise ValueError("Backend did not render the initial prompt")
    tokens = post(
        "tokenize",
        {"content": rendered, "add_special": True, "parse_special": True},
    ).get("tokens")
    if (
        not isinstance(tokens, list)
        or not tokens
        or any(type(t) is not int for t in tokens)
    ):
        raise ValueError("Backend did not provide integer prompt tokens")
    payload = {
        "prompt": tokens,
        "n_predict": max_generated_tokens,
        "cache_prompt": True,
        "stream": False,
    }
    responses = []
    for _ in range(2):
        response = post("completion", payload)
        generated = response.get("tokens_predicted")
        content = response.get("content")
        if (
            type(generated) is not int
            or not 0 <= generated <= max_generated_tokens
            or response.get("timings", {}).get("predicted_n") != generated
            or not isinstance(content, str)
            or (generated == 0 and content != "")
        ):
            raise ValueError("Backend did not honor the warm-up generation limit")
        responses.append(response)
    retained = responses[-1].get("timings", {}).get("cache_n")
    if type(retained) is not int or retained < 0 or retained > len(tokens):
        raise ValueError("Missing or invalid retained-prefix measurement")
    return {
        **render_evidence(request, rendered),
        "tokens_sha256": hashlib.sha256(json.dumps(tokens).encode()).hexdigest(),
        "prompt_tokens": len(tokens),
        "verified_cached_tokens": retained,
        # Backends may reevaluate different suffix lengths. Their actual cost
        # belongs to the scored request; do not demand identical cache tails.
        "cache_reused": retained > 0,
        "uncached_prompt_tokens": len(tokens) - retained,
        "cached_fraction": retained / len(tokens),
        "generated_tokens": sum(r["tokens_predicted"] for r in responses),
        "max_generated_tokens_per_request": max_generated_tokens,
        "generated_output_policy": "Discarded; never executed or added to scored messages",
        "scope": "full declared initial public prompt; no solution or tool observations",
        "qualification": "Next scored request must match this prefix and demonstrate reuse; this control alone does not prove its cache hit.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--max-generated-tokens", type=int, choices=(0, 1), default=0)
    args = parser.parse_args()
    parsed = urllib.parse.urlsplit(args.origin)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or not parsed.port
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
        or not 1 <= args.timeout <= 300
    ):
        raise ValueError("Expected a local explicit port and bounded timeout")
    raw, request = read_request(args.request)
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (args.output / "initial.request.json").write_bytes(raw)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    started = time.monotonic()
    calls = 0

    def post(endpoint, payload):
        nonlocal calls
        calls += 1
        stem = args.output / f"{calls:02d}-{endpoint}"
        write_json(stem.with_suffix(".request.json"), payload)
        before = time.monotonic()
        body = json.dumps(payload).encode()
        if len(body) > BYTE_CAP:
            raise ValueError("Warm-up HTTP request exceeds byte cap")
        req = urllib.request.Request(
            args.origin.rstrip("/") + "/" + endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
        )
        try:
            with opener.open(req, timeout=args.timeout) as response:
                result = response.read(BYTE_CAP + 1)
            if len(result) > BYTE_CAP:
                raise ValueError("Warm-up response exceeds byte cap")
            stem.with_suffix(".response.bin").write_bytes(result)
            return json.loads(result)
        finally:
            write_json(
                stem.with_suffix(".timing.json"),
                {"wall_seconds": time.monotonic() - before},
            )

    report = {"kind": "initial-prefix warm-up control", "passed": False}
    try:
        with cancellation(), deadline(args.timeout):
            report.update(
                warm(request, post, max_generated_tokens=args.max_generated_tokens),
                passed=True,
            )
    except Exception as error:
        report["error"] = {"type": type(error).__name__, "message": str(error)}
        raise
    finally:
        report.update(
            wall_seconds=time.monotonic() - started,
            initial_request_sha256=hashlib.sha256(raw).hexdigest(),
            scored_trial=False,
        )
        write_json(args.output / "result.json", report)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
