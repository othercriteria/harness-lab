"""Read bounded, independently attributed evidence for pre-trial memory stops."""

import json
import re


def _object(value):
    return value if isinstance(value, dict) else {}


def _number(value):
    if type(value) in (int, float) and 0 <= value <= 1e25:
        return value
    return None


def _scaled(value, factor):
    number = _number(value)
    return None if number is None else number * factor


def _samples(tail):
    # A bounded tail may start or end partway through a record.
    for line in tail.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            yield row


def _outer_reasons(trigger):
    units = {
        "minimum_available_memory_gib": ("Available RAM", "GiB", 1),
        "maximum_swap_out_mib": ("Swap-out growth", "MiB", 1),
        "maximum_memory_full_stall_fraction": ("Full memory stalls", "%", 100),
    }
    reasons = trigger.get("reasons")
    result = []
    for row in reasons if isinstance(reasons, list) else []:
        limit = _object(row).get("limit")
        if not isinstance(limit, str):
            continue
        if limit not in units:
            result.append(str(row.get("error") or limit))
            continue
        label, unit, scale = units[limit]
        for key in ("threshold", "measured"):
            value = _scaled(row.get(key), scale)
            if value is not None:
                result.append(f"{label} {key} {value:.2f} {unit}")
    return result


def _elapsed(sample, baseline):
    for key in ("monotonic", "time"):
        end = _number(sample.get(key))
        start = _number(baseline.get(key))
        if start is not None and end is not None and end >= start:
            return end - start
    return None


def setup_memory_guard(root, experiment, server_tail, read, tail):
    error = _object(experiment.get("error")).get("message")
    if not isinstance(error, str):
        error = ""
    swap = re.fullmatch(r"Global swap-out guard exceeded ([0-9]{1,12}) MiB", error)
    ram = re.fullmatch(r"Available RAM fell below [0-9]+ GiB", error)
    guard = _object(read(root / "memory/whole-command-global-guard.json"))
    if not guard:
        guard = _object(
            _object(read(root / "memory/result.json")).get("whole_command_global_guard")
        )
    trigger = _object(guard.get("trigger"))
    if not (swap or ram or trigger):
        return None

    inner = None
    if swap or ram:
        samples = _samples(tail(root / "experiment/telemetry.jsonl"))
        last = next(reversed(list(samples)), {})
        baseline = _object(read(root / "experiment/resources-before.json"))
        growth = _number(last.get("swap_out_growth_bytes"))
        if growth is None:
            start = _number(baseline.get("swap_out_bytes"))
            end = _number(last.get("swap_out_bytes"))
            if start is not None and end is not None and end >= start:
                growth = end - start
        inner = dict(
            reason=error,
            elapsed_s=_elapsed(last, baseline),
            swap_growth_mib=_scaled(growth, 2**-20),
            available_gib=_scaled(last.get("available"), 2**-30),
            stall_percent=_number(last.get("interval_full_memory_stall_percent")),
        )

    outer = None
    samples = list(_samples(tail(root / "memory/whole-command-global-samples.jsonl")))
    if guard or samples:
        sample = trigger or (samples[-1] if samples else {})
        label = "Trigger sample" if trigger else "Last retained sample"
        if swap and not trigger:
            threshold = int(swap[1])
            for row in samples:
                growth = _number(row.get("swap_out_growth_mib"))
                if growth is not None and growth > threshold:
                    sample = row
                    label = (
                        "First retained outer sample above the server owner's threshold"
                    )
                    break
        triggered = None
        if trigger:
            triggered = True
        elif (
            guard.get("enabled") is True
            and "trigger" in guard
            and guard["trigger"] is None
        ):
            triggered = False
        outer = dict(
            triggered=triggered,
            elapsed_s=_elapsed(
                _object(sample.get("sample")), _object(guard.get("baseline"))
            ),
            reasons=_outer_reasons(trigger),
            sample_label=label,
            swap_growth_mib=_number(sample.get("swap_out_growth_mib")),
            available_gib=_scaled(
                _object(sample.get("sample")).get("available_bytes"), 2**-30
            ),
            stall_percent=_scaled(sample.get("memory_full_stall_fraction"), 100),
        )
    verified = _object(read(root / "memory/cleanup.json")).get("verified")
    phase = "Before first trial"
    if (
        inner
        and experiment.get("model_load_seconds") is None
        and "load_tensors:" in server_tail
    ):
        phase = "Model loading before first trial"
    return dict(
        phase=phase,
        inner=inner,
        outer=outer,
        cleanup_verified=verified if type(verified) is bool else None,
    )
