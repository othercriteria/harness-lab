"""Conservative cancellation debit for an owned, awake, pinned llama-server."""

import hashlib
import http.client
import re
import socket
import threading
import time
from contextlib import closing

from harness_lab.inference.endpoint import EndpointOwnershipError, owned_listener

_COUNTERS = ("tokens_predicted_total", "requests_processing", "requests_deferred")
_MAX_BYTES = 64 * 1024
_ERRORS = (
    EndpointOwnershipError,
    OSError,
    ValueError,
    KeyError,
    TypeError,
    http.client.HTTPException,
)


def _remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError("accounting deadline expired")
    return seconds


def _shutdown(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _counters(body):
    values = {}
    for line in body.decode("utf-8").splitlines():
        if not line.startswith("llamacpp:"):
            continue
        parts = line.removeprefix("llamacpp:").split()
        if not parts or parts[0] not in _COUNTERS:
            continue
        # The pinned server converts to double and uses defaultfloat with six
        # significant digits. Scientific notation can hide distinct integers.
        if (
            len(parts) != 2
            or parts[0] in values
            or not re.fullmatch(r"[0-9]{1,6}", parts[1])
        ):
            raise ValueError("ambiguous or imprecise metrics counter")
        values[parts[0]] = int(parts[1])
    if set(values) != set(_COUNTERS):
        raise ValueError("missing required metrics counter")
    return values


def _sample(origin, owner, deadline):
    port = owner["port"]
    if (
        type(port) is not int
        or not 0 < port < 65536
        or origin != f"http://127.0.0.1:{port}"
    ):
        raise ValueError("metrics origin differs from owned loopback listener")
    _remaining(deadline)
    if owned_listener(owner["identity"], port) != owner:
        raise ValueError("metrics listener ownership mismatch")
    with closing(
        http.client.HTTPConnection("127.0.0.1", port, timeout=_remaining(deadline))
    ) as conn:
        conn.connect()
        timer = threading.Timer(_remaining(deadline), _shutdown, args=(conn.sock,))
        timer.start()
        try:
            conn.request("GET", "/metrics", headers={"Accept": "text/plain"})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise ValueError("metrics returned non-200 status")
                epoch = response.getheader("Process-Start-Time-Unix")
                if not isinstance(epoch, str) or not re.fullmatch(
                    r"[0-9]{1,20}", epoch
                ):
                    raise ValueError("missing or ambiguous metrics process epoch")
                body = response.read(_MAX_BYTES + 1)
                if len(body) > _MAX_BYTES:
                    raise ValueError("metrics response too large")
        finally:
            timer.cancel()
            timer.join()
    counters = _counters(body)
    if owned_listener(owner["identity"], port) != owner:
        raise ValueError("metrics listener changed during snapshot")
    _remaining(deadline)
    return {
        "owner": owner,
        "epoch": epoch,
        "sample_monotonic": time.monotonic(),
        "body_sha256": hashlib.sha256(body).hexdigest(),
        **counters,
    }


def _idle(snapshot):
    return snapshot["requests_processing"] == snapshot["requests_deferred"] == 0


def begin_accounting(origin, owner, *, deadline):
    """Bracket a fresh dispatch. Failure preserves ordinary full reservation."""
    try:
        before = _sample(origin, owner, deadline)
        if not _idle(before):
            return {
                "ok": False,
                "reason": "backend not idle before dispatch",
                "sample": before,
            }
        return {"ok": True, "sample": before}
    except _ERRORS as exc:
        return {"ok": False, "reason": f"{type(exc).__name__}: {exc}"}


def reconcile_cancellation(origin, owner, before, *, cap, reasoning_bytes, deadline):
    """After socket close, bound the debit from observed generation to final idle.

    Caller owns the pinned, single-slot, non-sleeping backend, captured before
    dispatch, observed the interrupted stream, and has issued no follow-up.
    Other completed generations in the interval can only increase the delta.
    """
    if type(cap) is not int or cap < 1:
        raise ValueError("invalid request cap")
    result = {
        "charge": cap,
        "basis": "full_reservation",
        "usage_exact": False,
        "before": before,
        "after": None,
    }
    try:
        if before["ok"] is not True:
            raise ValueError("no valid pre-dispatch snapshot")
        start = before["sample"]
        if start["owner"] != owner or not _idle(start):
            raise ValueError("invalid baseline owner or activity")
        if type(reasoning_bytes) is not int or reasoning_bytes <= 0:
            raise ValueError("no observed generation on interrupted stream")
        while True:
            after = _sample(origin, owner, deadline)
            result["after"] = after
            if (
                after["epoch"] != start["epoch"]
                or after["sample_monotonic"] <= start["sample_monotonic"]
            ):
                raise ValueError("metrics epoch or sample order changed")
            delta = after["tokens_predicted_total"] - start["tokens_predicted_total"]
            if delta < 0:
                raise ValueError("generation counter decreased")
            if _idle(after):
                if delta == 0:
                    raise ValueError("zero generation delta after observed output")
                return result | {
                    "charge": min(cap, delta),
                    "basis": "owned_metrics_upper_bound",
                    "reason": "lifetime generation delta across idle endpoints",
                    "global_predicted_delta": delta,
                }
            time.sleep(min(0.02, _remaining(deadline)))
    except _ERRORS as exc:
        return result | {"reason": f"{type(exc).__name__}: {exc}"}
