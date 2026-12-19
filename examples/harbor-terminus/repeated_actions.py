"""Find identical exchanges, changing results and shared Bash blocks in a Worker trace."""

import argparse
import hashlib
import json
import math
import re
from bisect import bisect_left
from itertools import groupby, pairwise
from pathlib import Path

REPORT_LIMIT = 20
REQUEST = re.compile(r"tool-(\d+)\.request\.json")


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def exchanges(root):
    records = []
    for path in root.glob("tool-*.request.json"):
        if match := REQUEST.fullmatch(path.name):
            records.append((int(match[1]), path))
    events = []
    for number, path in sorted(records):
        request = read(path)
        mode = request.get("mode")
        name = request.get("name") or mode
        arguments = request.get("arguments", {})
        result_path = path.with_name(path.name.replace(".request.", ".result."))
        interface = request.get("public_interface") or request.get("interface") or {}
        public_name = interface.get("tool") or ("bash" if name == "execute" else name)
        event = {"number": number, "name": public_name, "signature": None}
        if (
            name == "execute"
            and public_name in ("bash", "run_checks")
            and isinstance(arguments.get("command"), str)
            and result_path.exists()
        ):
            result = read(result_path)
            if all(key in result for key in ("stdout", "stderr", "returncode")):
                observation = [
                    result.get(key)
                    for key in ("stdout", "stderr", "returncode", "stopped_by")
                ]
                action = [
                    public_name,
                    interface,
                    arguments,
                    request.get("timeout"),
                    request.get("command_budget"),
                ]
                event.update(
                    request_digest=digest(action),
                    signature=digest([*action, observation]),
                    observation_digest=digest(observation),
                    command=(interface.get("arguments") or {}).get(
                        "command", arguments["command"]
                    ),
                    mtime=result_path.stat().st_mtime,
                    wall_seconds=result.get("wall_seconds"),
                )
        events.append(event)
    return events


def observation_times(root):
    """Use recorded tool-message times. File times only disambiguate repeated commands."""
    path = root / "trajectory.json"
    if not path.exists():
        return {}
    commands = {}
    times = {}
    for message in read(path).get("messages", []):
        for call in message.get("tool_calls") or []:
            function = call.get("function") or {}
            if call.get("id") and function.get("name") in ("bash", "run_checks"):
                args = function.get("arguments", {})
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        continue
                if isinstance(args, dict) and isinstance(args.get("command"), str):
                    commands[call.get("id")] = (function["name"], args["command"])
        if message.get("role") == "tool":
            command = commands.get(message.get("tool_call_id"))
            timestamp = (message.get("extra") or {}).get("timestamp")
            if (
                command is not None
                and type(timestamp) in (int, float)
                and math.isfinite(timestamp)
            ):
                times.setdefault(command, []).append(timestamp)
    for stamps in times.values():
        stamps.sort()
    return times


def spans(events):
    # Include the offset so a missing tool index breaks a run.
    for (_, signature), group in groupby(
        enumerate(events),
        key=lambda item: (item[1]["number"] - item[0], item[1]["signature"]),
    ):
        indexed = list(group)
        if signature and len(indexed) >= 2:
            yield indexed[0][0], indexed[-1][0]


def varying_results(events, *, include_commands):
    """Group completed requests across the attempt, including intervening edits."""
    groups = {}
    for event in events:
        if event["signature"]:
            groups.setdefault(event["request_digest"], []).append(event)
    for group in groups.values():
        if len(group) < 3:
            continue
        distinct = len({event["signature"] for event in group})
        if distinct > 1:
            result = {
                "tool": group[0]["name"],
                "indices": [event["number"] for event in group],
                "distinct_results": distinct,
            }
            if include_commands:
                result["command"] = group[0]["command"]
            yield result


def _clean_stamps(events, times):
    """Require a unique nearest same-command time and strictly increasing matches."""
    stamps = []
    for event in events:
        candidates = times.get((event["name"], event["command"]), [])
        target = event["mtime"]
        pos = bisect_left(candidates, target)
        # Include one more neighbor on each side to catch duplicate timestamps.
        nearby = sorted(
            (abs(t - target), t) for t in candidates[max(0, pos - 2) : pos + 2]
        )
        if (
            not nearby
            or nearby[0][0] > 1
            or (len(nearby) > 1 and nearby[0][0] == nearby[1][0])
            or (stamps and stamps[-1] >= nearby[0][1])
        ):
            return None
        stamps.append(nearby[0][1])
    return stamps


def _cycle_spans(events):
    """Find maximal periodic stretches, ignoring an incomplete final rotation."""
    for width in (2, 3):
        start = 0
        while start + 2 * width <= len(events):
            pattern = [e["signature"] for e in events[start : start + width]]
            if None in pattern or len(set(pattern)) != width:
                start += 1
                continue
            end = start
            while (
                end < len(events)
                and events[end]["number"] == events[start]["number"] + end - start
                and events[end]["signature"] == pattern[(end - start) % width]
            ):
                end += 1
            complete = (end - start) // width
            if complete >= 2:
                yield start, start + complete * width, width
            # A new pattern may start in the suffix of the previous one.
            start = max(start + 1, end - width + 1)


def _boundaries(events):
    """Report checkpoint calls and inclusive missing ranges without expanding holes."""
    return {
        "checkpoint_context": [
            e["number"] for e in events if e["name"] == "checkpoint_context"
        ],
        "missing_ranges": [
            [a["number"] + 1, b["number"] - 1]
            for a, b in pairwise(events)
            if b["number"] > a["number"] + 1
        ],
    }


def _elapsed(events, times):
    stamps = _clean_stamps(events, times)
    return round(stamps[-1] - stamps[0], 3) if stamps else None


def short_cycles(events, times, *, include_commands):
    spans = sorted(_cycle_spans(events))
    reports = []
    for start, end, width in spans[:REPORT_LIMIT]:
        members = events[start:end]
        pattern = members[:width]
        indices = [e["number"] for e in members]
        report = dict(
            tools=[e["name"] for e in pattern],
            signatures=[e["signature"] for e in pattern],
            cycle_length=width,
            indices=indices,
            gaps=[b - a for a, b in pairwise(indices)],
            distinct_observations=len({e["observation_digest"] for e in pattern}),
            repeat_seconds=_elapsed(members, times),
            **_boundaries(events[max(0, start - 1) : end + 1]),
        )
        if include_commands:
            report["commands"] = [e["command"] for e in pattern]
        reports.append(report)
    return reports, len(spans) > REPORT_LIMIT


def recurrent_exchanges(events, times, *, include_commands):
    """Count a new visit only after an intervening recorded tool, never a hole alone."""
    visits = {}
    results = {}
    for pos, event in enumerate(events):
        sig = event["signature"]
        if sig:
            results.setdefault(event["request_digest"], set()).add(sig)
            group = visits.setdefault(sig, [])
            if not group or group[-1][1] != pos - 1:
                group.append((pos, pos))
            else:
                group[-1] = (group[-1][0], pos)

    reports = []
    for sig, group in visits.items():
        if len(group) < 2:
            continue
        if len(reports) == REPORT_LIMIT:
            return reports, True
        starts = [events[a] for a, _ in group]
        indices = [e["number"] for e in starts]
        ends = [events[b]["number"] for _, b in group]
        first = starts[0]
        report = dict(
            tool=first["name"],
            signature=sig,
            indices=indices,
            visit_ends=ends,
            gaps=[b - a for a, b in zip(ends, indices[1:])],
            distinct_observations=len(results[first["request_digest"]]),
            repeat_seconds=_elapsed(starts, times),
            **_boundaries(events[group[0][0] : group[-1][1] + 1]),
        )
        if include_commands:
            report["command"] = first["command"]
        reports.append(report)
    return reports, False


def multiline_reuse(events):
    """Count disjoint bytes covered by three-line windows from earlier Bash calls."""
    seen = {}
    matches = []
    total = repeated = 0
    threshold = None
    for event in events:
        if event["name"] != "bash" or not event["signature"]:
            continue
        number = event["number"]
        data = event["command"].encode()
        total += len(data)
        lines = data.splitlines(keepends=True)
        current = set()
        start = end = covered = shared = 0
        first_source = None
        for i, line in enumerate(lines):
            end += len(line)
            if i < 2:
                continue
            if end - start >= 32:
                key = hashlib.sha256(data[start:end]).digest()
                current.add(key)
                if key in seen:
                    if first_source is None:
                        first_source = seen[key]
                    shared += end - max(start, covered)
                    covered = end
            start += len(lines[i - 2])
        # Never count a block twice within the first command containing it.
        for key in current:
            seen.setdefault(key, number)
        if shared:
            repeated += shared
            seconds = event.get("wall_seconds")
            if (
                type(seconds) not in (int, float)
                or not math.isfinite(seconds)
                or seconds < 0
            ):
                seconds = None
            matches.append(
                {
                    "tool": number,
                    "earlier_tool": first_source,
                    "repeated_bytes": shared,
                    "command_bytes": len(data),
                    "wall_seconds": seconds,
                }
            )
            if threshold is None and len(matches) >= 3 and repeated >= 2048:
                threshold = number
    return {
        "command_bytes": total,
        "repeated_bytes": repeated,
        "first_threshold_tool": threshold,
        "matches": matches,
    }


def exact_repeats(events):
    """Count each signed event once against its nearest previous occurrence."""
    last_pos = {}
    total = adjacent = gap_only = revisit = timed = 0
    wall = 0.0
    for pos, event in enumerate(events):
        sig = event["signature"]
        if not sig:
            continue
        prev = last_pos.get(sig)
        if prev is not None:
            total += 1
            if pos == prev + 1:
                if event["number"] == events[prev]["number"] + 1:
                    adjacent += 1
                else:
                    gap_only += 1
            else:
                revisit += 1
            seconds = event.get("wall_seconds")
            if (
                type(seconds) in (int, float)
                and math.isfinite(seconds)
                and seconds >= 0
            ):
                timed += 1
                wall += seconds
        last_pos[sig] = pos
    return {
        "total": total,
        "adjacent": adjacent,
        "gap_only": gap_only,
        "revisit": revisit,
        "timed": timed,
        "known_wall_seconds": round(wall, 3),
    }


def analyze(root, *, include_commands=False):
    events = exchanges(root)
    matches = list(spans(events))
    signatures = [e["signature"] for e in events if e["signature"]]
    times = observation_times(root) if len(set(signatures)) < len(signatures) else {}
    bursts = []
    for start, end in matches:
        first, last = events[start], events[end]
        stamps = _clean_stamps(events[start : end + 1], times)
        count = end - start + 1
        following = events[end + 1] if end + 1 < len(events) else None
        if following and following["number"] != last["number"] + 1:
            following = None
        burst = {
            "tool": first["name"],
            "first": first["number"],
            "last": last["number"],
            "calls": count,
            "signature": first["signature"],
            "repeat_seconds": round(stamps[-1] - stamps[0], 3) if stamps else None,
            "after_third_seconds": round(stamps[-1] - stamps[2], 3)
            if stamps and count >= 3
            else None,
            "next_tool": following["name"] if following else None,
        }
        if include_commands:
            burst["command"] = first["command"]
            burst["next_command"] = following.get("command") if following else None
        bursts.append(burst)
    cycles, cycles_truncated = short_cycles(
        events, times, include_commands=include_commands
    )
    recurrences, recurrences_truncated = recurrent_exchanges(
        events, times, include_commands=include_commands
    )
    adjacent = sum(
        a["signature"] is not None
        and b["signature"] is not None
        and a["number"] + 1 == b["number"]
        for a, b in pairwise(events)
    )
    return {
        "tool_records": len(events),
        "shell_exchanges": len(signatures),
        "adjacent_pairs": adjacent,
        "exact_repeats": exact_repeats(events),
        "bursts": bursts,
        "varying_results": list(
            varying_results(events, include_commands=include_commands)
        ),
        "cycles": cycles,
        "cycles_truncated": cycles_truncated,
        "recurrences": recurrences,
        "recurrences_truncated": recurrences_truncated,
        "multiline_reuse": multiline_reuse(events),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument(
        "--include-commands",
        action="store_true",
        help="Include literal untrusted shell text in JSON",
    )
    args = parser.parse_args()
    if not args.trace.is_dir():
        parser.error("expected a Worker trace directory")
    print(
        json.dumps(
            analyze(args.trace, include_commands=args.include_commands), indent=2
        )
    )
