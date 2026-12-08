"""Bound action recovery for the local Qwen / Harbor 0.27.0 comparison."""

import json
import time

from harbor.agents.terminus_2.terminus_2 import Terminus2
from harbor.llms.base import ContextLengthExceededError, OutputLengthExceededError
from tenacity import retry, retry_if_exception, stop_after_attempt

LENGTH_ERRORS = (ContextLengthExceededError, OutputLengthExceededError)


class BoundedTerminus2(Terminus2):
    def version(self):
        return super().version() + "+lab.recovery1"

    @retry(
        stop=stop_after_attempt(3),
        retry=retry_if_exception(
            lambda exc: (
                isinstance(exc, Exception) and not isinstance(exc, LENGTH_ERRORS)
            )
        ),
        reraise=True,
    )
    async def _action_call(self, chat, prompt):
        # Preserve upstream's transient-error retries and completed-call timings.
        start = time.monotonic()
        reply = await chat.chat(prompt, **self._llm_call_kwargs)
        self._api_request_times.append((time.monotonic() - start) * 1000)
        return reply

    def _record_recovery(self, event, **fields):
        with (self.logs_dir / "length-recovery.jsonl").open("a") as stream:
            print(json.dumps({"event": event, **fields}), file=stream)

    async def _query_llm(self, chat, prompt, original_instruction="", session=None):
        try:
            return await self._action_call(chat, prompt)
        except LENGTH_ERRORS as exc:
            if session is None:
                raise
            self._record_recovery(
                "length_limit",
                cause=type(exc).__name__,
                history_messages=len(chat.messages),
            )

        # The initial user message holds the task, tool contract and any skills.
        # The terminal and cumulative Harbor clocks stay live across this reset.
        initial = self._trajectory_steps[0].message
        screen = await session.capture_pane(capture_entire=False)
        retry_prompt = (
            initial + "\n\nYour previous action request reached a token limit. "
            "Its commands were not executed. Earlier workspace changes persist. "
            "Use this current terminal screen to choose one concise next action.\n\n"
            + self._limit_output_length(screen or "")
        )
        chat.messages.clear()
        chat.reset_response_chain()
        self._pending_handoff_prompt = retry_prompt
        self._record_recovery("fresh_request", prompt_bytes=len(retry_prompt.encode()))
        try:
            reply = await self._action_call(chat, retry_prompt)
        except LENGTH_ERRORS as exc:
            self._record_recovery("length_limit_after_reset", cause=type(exc).__name__)
            # Harbor grades the saved artifact for both of these exception types.
            raise type(exc)(
                "Terminus action reached a second length limit after a fresh-context retry"
            ) from exc
        self._record_recovery("response_received")
        return reply
