"""Separate backend sampler extensions from the Worker's request controls."""

# Reserve conditional fields even on turns that omit them. Otherwise a sampler
# could turn streaming or thinking back on, or change the menu's decoding rules.
_REQUEST_FIELDS = frozenset(
    {
        "model",
        "messages",
        "tools",
        "tool_choice",
        "stream",
        "stream_options",
        "cache_prompt",
        "seed",
        "max_tokens",
        "chat_template_kwargs",
        "reasoning_budget_tokens",
        "reasoning_budget_message",
        # Alternate inputs and controls on OpenAI-compatible llama.cpp servers.
        "prompt",
        "max_completion_tokens",
        "n_predict",
        "n",
        "chat_template",
        "reasoning_effort",
        "enable_thinking",
    }
)


def validate_sampling(sampling):
    """Reject conflicting top-level keys without rewriting sampler options."""
    if not isinstance(sampling, dict) or not all(isinstance(k, str) for k in sampling):
        raise ValueError("Sampling must be a JSON object with string keys")
    conflicts = _REQUEST_FIELDS.intersection(sampling)
    if conflicts:
        names = ", ".join(sorted(conflicts))
        raise ValueError(f"Sampling cannot set Worker request fields: {names}")
