"""CPU-only controls for the pinned Harbor controller. Run with its Python."""

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from harbor.agents.terminus_2.terminus_json_plain_parser import TerminusJSONPlainParser
from harbor.llms.base import (
    ContextLengthExceededError,
    LLMResponse,
    OutputLengthExceededError,
)
from harbor.llms.chat import Chat
from terminus_recovery import BoundedTerminus2


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.agent = object.__new__(BoundedTerminus2)
        self.agent.logs_dir = Path(scratch.name)
        self.agent._trajectory_steps = [
            SimpleNamespace(message="Original task and protocol")
        ]
        self.agent._api_request_times = []
        self.agent._llm_call_kwargs = {"seed": 19550}
        self.model = Mock()
        self.chat = Chat(self.model)
        self.chat.messages.append(
            {"role": "assistant", "content": "obsolete terminal state"}
        )
        self.session = AsyncMock()
        self.session.capture_pane.return_value = "current terminal state"
        self.reply = LLMResponse(
            content=json.dumps(
                {
                    "analysis": "Inspect the workspace.",
                    "plan": "Print the path.",
                    "commands": [{"keystrokes": "pwd\n", "duration": 0.1}],
                    "task_complete": False,
                }
            )
        )

    def responses(self, *outputs):
        remaining = iter(outputs)
        self.requests = []

        async def respond(prompt, message_history, **kwargs):
            self.requests.append((prompt, list(message_history), kwargs))
            response = next(remaining)
            if isinstance(response, BaseException):
                raise response
            return response

        self.model.call = AsyncMock(side_effect=respond)

    async def query(self):
        return await self.agent._query_llm(
            self.chat, "Continue", "Original task", self.session
        )

    async def test_normal_call(self):
        self.responses(self.reply)
        self.assertIs(await self.query(), self.reply)
        self.assertTrue(self.requests[0][1])
        self.session.capture_pane.assert_not_awaited()

    async def test_one_fresh_request_can_act(self):
        self.responses(
            OutputLengthExceededError("length", "discarded partial action"), self.reply
        )
        reply = await self.query()
        (command,) = TerminusJSONPlainParser().parse_response(reply.content).commands
        self.assertEqual(command.keystrokes, "pwd\n")
        self.assertEqual(len(self.requests), 2)
        prompt, history, kwargs = self.requests[1]
        self.assertEqual(history, [])
        self.assertEqual(kwargs["seed"], 19550)
        self.assertIn("Original task and protocol", prompt)
        self.assertIn("current terminal state", prompt)
        self.assertNotIn("discarded partial action", prompt)
        self.assertEqual(self.agent._pending_handoff_prompt, prompt)

    async def test_second_length_failure_is_terminal(self):
        self.responses(
            ContextLengthExceededError("full"), OutputLengthExceededError("again")
        )
        with self.assertRaisesRegex(OutputLengthExceededError, "second length limit"):
            await self.query()
        self.assertEqual(len(self.requests), 2)
        events = (
            (self.agent.logs_dir / "length-recovery.jsonl").read_text().splitlines()
        )
        self.assertEqual(json.loads(events[-1])["event"], "length_limit_after_reset")

    async def test_cancellation_propagates_during_recovery(self):
        self.responses(OutputLengthExceededError("length"), asyncio.CancelledError())
        with self.assertRaises(asyncio.CancelledError):
            await self.query()
        self.assertEqual(len(self.requests), 2)


if __name__ == "__main__":
    unittest.main()
