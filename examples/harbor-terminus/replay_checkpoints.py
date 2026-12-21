"""Account for measured Worker resets in one trusted local trace, without a model."""

import argparse
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_bytes())


def fingerprint(message):
    return message["tool_call_id"], hashlib.sha256(message["content"].encode()).digest()


def last_results(messages):
    """A single model response can request several tools."""
    result = []
    for message in reversed(messages):
        if message.get("role") != "tool":
            break
        result.append(message)
    return result[::-1]


def usage(worker, number):
    path = worker / f"request-{number:03d}.response.bin"
    if path.exists():
        return (read(path).get("usage") or {}).get("completion_tokens")
    return None


def first_actions(start, records):
    """Count history mentions and exact display repeats, never infer intent."""
    seen = {r["command"] for r in records[:start]}
    for record in records[start : start + 3]:
        command = record["command"]
        if command.startswith("checkpoint_context ("):
            break
        yield {
            "id": record["id"],
            "history_mentioned": "/history/" in command,
            "manifest_mentioned": "/history/manifest.json" in command,
            "repeat_display": command in seen,
            "output_bytes": record["output_bytes"],
        }
        seen.add(command)


def offers(worker):
    """Include checkpoint invitations that ended in a handoff or no reset."""
    for path in sorted(worker.glob("context-checkpoint-request-*.json")):
        invitation = read(path)
        pressure = invitation.get("context_pressure")
        if not pressure:
            continue
        sequence = path.stem[-3:]
        first = pressure["model_calls"] + 1
        repair = (
            worker / f"context-checkpoint-repair-request-{sequence}.json"
        ).exists()
        prefix = "context-checkpoint-repair" if repair else "context-checkpoint"
        reply = worker / f"{prefix}-response-{sequence}.json"
        response = read(reply) if reply.exists() else {}
        yield {
            "sequence": int(sequence),
            "headroom": pressure["available_completion_tokens"],
            "trigger": pressure["threshold_tokens"],
            "first_request": first,
            "repair": repair,
            "reply_status": response.get("status"),
            "accepted_tool": response.get("accepted_tool"),
            "generated": [usage(worker, first + n) for n in range(1 + repair)],
        }


def replay(worker):
    """Pressure payloads are speculative. Only request-NNN files count as sent.

    A matching tool message proves inclusion in an outgoing payload only.
    Quoted text, excerpts and a later cat of the archive are different events.
    """
    boundaries = []
    # A checkpoint invitation can end the trial without an applied reset.
    checkpoint_calls = {
        offer["first_request"] + offset
        for offer in offers(worker)
        for offset in range(1 + offer["repair"])
    }
    for path in sorted(worker.glob("fresh-context-reset-*.json")):
        event = read(path)
        pressure = event.get("context_pressure")
        if event["status"] != "applied" or not pressure:
            continue
        first = pressure["model_calls"] + 1
        resumed = event["model_calls"] + 1
        if not 0 <= resumed - first <= 2:
            raise ValueError(f"Unexpected checkpoint range at {path.name}")
        checkpoint_calls.update(range(first, resumed))
        boundaries.append((path.stem[-3:], event, first, resumed))

    manifests = sorted(worker.glob("observations-*.manifest.json"))
    records = read(manifests[-1])["observations"] if manifests else None
    sent = {}
    for path in sorted(worker.glob("request-*.request.json")):
        number = int(path.name.split(".")[0].split("-")[1])
        label = "checkpoint" if number in checkpoint_calls else "ordinary"
        for message in read(path)["messages"]:
            if message.get("role") == "tool" and isinstance(
                message.get("content"), str
            ):
                sent.setdefault(fingerprint(message), set()).add(label)

    for sequence, event, first, resumed in boundaries:
        pressure = event["context_pressure"]
        unsent = worker / f"context-{first:03d}.pressure.request.json"
        delivery = None
        if unsent.exists():
            delivery = []
            for message in last_results(read(unsent)["messages"]):
                if not isinstance(message.get("content"), str):
                    delivery.append({"delivery": "nontext"})
                    continue
                kinds = sent.get(fingerprint(message), set())
                delivery.append(
                    {
                        "delivery": "ordinary"
                        if "ordinary" in kinds
                        else "checkpoint_only"
                        if kinds
                        else "absent",
                        "message_bytes": len(message["content"].encode()),
                    }
                )
        before = worker / f"context-{first - 1:03d}.usage.json"
        note = worker / f"context-checkpoint-{sequence}.json"
        text = event["notice"]["content"]
        _, marker, evidence = text.partition("\nHistorical evidence:\n")
        after = worker / f"context-{resumed:03d}.usage.json"
        yield {
            "reset": int(sequence),
            "next_request": resumed,
            "trigger": pressure["threshold_tokens"],
            "before_turn": read(before)["available_completion_tokens"]
            if before.exists()
            else None,
            "after_turn": pressure["available_completion_tokens"],
            "first_prompt_tokens": read(after).get("observed_prompt_tokens")
            if after.exists()
            else None,
            "first_actions": list(first_actions(event["tool_calls"], records))
            if records is not None
            else None,
            "turn_generated": usage(worker, first - 1),
            "last_results": delivery,
            "skipped_for_space": event.get("summary_skipped_insufficient_headroom"),
            "checkpoint_generated": [usage(worker, n) for n in range(first, resumed)],
            "notice_bytes": len(text.encode()),
            "summary_bytes": len(read(note)["summary"].encode())
            if note.exists()
            else None,
            "excerpt_section_bytes": len((marker + evidence).encode()),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path, help="Trusted Worker trace directory")
    root = parser.parse_args().worker
    print(
        json.dumps(
            {"offers": list(offers(root)), "resets": list(replay(root))}, indent=2
        )
    )
