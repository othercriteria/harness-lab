"""Policy for checkpoint response choices and continuation time reserves."""

from enum import Enum, auto

# Minimum measured completion headroom for a context checkpoint: completion
# tokens remaining after the safety margin. Distinct from the configurable
# earlier trigger (headroom_tokens) and from the reply budget.
MIN_CHECKPOINT_HEADROOM_TOKENS = 2560


# Reserve time for a continuation after its summary has already been paid for.
SAVED_PRESSURE_RESET_SECONDS = 15


def reset_time_floor(
    admission_seconds: float, *, saved_pressure_checkpoint: bool
) -> float:
    if saved_pressure_checkpoint:
        return min(admission_seconds, SAVED_PRESSURE_RESET_SECONDS)
    return admission_seconds


class CheckpointResponses(Enum):
    """Responses the configuration permits when the Worker is outside a scope."""

    CHECKPOINT_ONLY = auto()
    CHECKPOINT_OR_FINISH = auto()

    @classmethod
    def from_limits(cls, limits: object) -> "CheckpointResponses":
        """Parse the finalization-related fields from live or archived JSON."""
        if isinstance(limits, dict) and limits.get("structured_finalization") is True:
            policy = limits.get("fresh_context")
            if (
                isinstance(policy, dict)
                and policy.get("trigger") == "context_headroom"
                and policy.get("summary_checkpoint") is True
                and policy.get("continuation_mode", "continue") == "continue"
            ):
                return cls.CHECKPOINT_OR_FINISH
        return cls.CHECKPOINT_ONLY

    def allows_finalization(self, *, scoped: bool = False) -> bool:
        return self is CheckpointResponses.CHECKPOINT_OR_FINISH and scoped is False


def allow_finalization(limits: object, *, scoped: object = False) -> bool:
    """Check raw settings. Only the exact boolean False denotes an inactive scope."""
    return (
        scoped is False
        and CheckpointResponses.from_limits(limits).allows_finalization()
    )
