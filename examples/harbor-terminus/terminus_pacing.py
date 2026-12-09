"""Opt-in terminal pacing for the pinned Harbor Bash/tmux runner."""

import asyncio
import json
import math
import re
import shlex
import time
from uuid import uuid4

from harbor.agents.terminus_2.terminus_2 import Terminus2

# Only a short foreground command or an && chain of these commands. Explicit
# waits, editors, shell programs and non-final batch items keep upstream pacing.
INVOCATION = (
    r"(?:cobc|gcc|cc|head|wc|ls|cat|stat|file|pwd|diff|cmp|sha256sum|cd|echo|od)"
    r"(?: +[A-Za-z0-9_./,:@%+=-]+)*"
)
SIMPLE_LINE = re.compile(rf"{INVOCATION}(?: +&& +{INVOCATION})*\n")


class PacedTerminus2(Terminus2):
    def version(self):
        return super().version() + "+lab.pacing1"

    async def setup(self, environment):
        self._marker = f"/tmp/.harbor-pacing-{uuid4().hex}"
        self._prior_lines = set()
        root = self._marker
        # PS0 runs after Bash accepts a complete command. Only the next primary
        # prompt can acknowledge it. Neither hook adds bytes to the terminal's
        # input stream. The record is advisory and lives in the agent sandbox.
        if {"PS0", "PROMPT_COMMAND"}.intersection(self._extra_env):
            raise ValueError(
                "Completion-aware pacing requires unused Bash prompt hooks"
            )
        created = await environment.exec(
            command=f"mkdir -m 700 {root}", user=environment.default_user
        )
        if created.return_code:
            raise RuntimeError("Could not initialize the terminal pacing directory")
        self._extra_env.update(
            PS0=f"$(if [[ -f {root}/armed ]]; then command mv -f {root}/armed {root}/started; fi)",
            PROMPT_COMMAND=(
                f"export -n PS0 PROMPT_COMMAND; if [[ -f {root}/started ]]; then "
                f"( command cat {root}/started && "
                f"builtin fc -ln -1 ) > {root}/result.tmp 2>/dev/null; "
                f"command mv -f {root}/result.tmp {root}/result; command rm -f {root}/started; fi"
            ),
        )
        await super().setup(environment)

    async def _execute_commands(self, commands, session):
        # Reuse upstream timeout handling, key delivery, output limiting and
        # incremental capture. A proxy only changes the wait on eligible sends.
        instrumented = _PacedBatch(self, session, len(commands))
        return await super()._execute_commands(commands, instrumented)


class _PacedBatch:
    def __init__(self, agent, session, count):
        self.agent = agent
        self.session = session
        self.remaining = count

    def __getattr__(self, name):
        return getattr(self.session, name)

    async def _exec(self, command):
        return await self.session.environment.exec(
            command=command, user=self.session._user
        )

    async def send_keys(self, keys, *, block, min_timeout_sec):
        self.remaining -= 1
        started = time.monotonic()
        line = keys.removesuffix("\n")
        eligible = (
            not self.remaining
            and min_timeout_sec >= 1
            and len(keys) <= 1024
            and SIMPLE_LINE.fullmatch(keys)
            and line not in self.agent._prior_lines
        )
        self.agent._prior_lines.update(keys.splitlines())
        reason = "stock"
        if eligible:
            reason = await self._send_until_prompt(keys, min_timeout_sec)
        else:
            await self.session.send_keys(
                keys, block=block, min_timeout_sec=min_timeout_sec
            )
        with (self.agent.logs_dir / "terminal-waits.jsonl").open("a") as stream:
            print(
                json.dumps(
                    {
                        "requested_s": min_timeout_sec,
                        "elapsed_s": time.monotonic() - started,
                        "reason": reason,
                    }
                ),
                file=stream,
            )

    async def _send_until_prompt(self, keys, requested):
        root = self.agent._marker
        ticket = uuid4().hex
        armed = False
        try:
            async with asyncio.timeout(1):
                result = await self._exec(
                    f"printf '%s\\n' {ticket} > {root}/next && mv -f {root}/next {root}/armed"
                )
                armed = result.return_code == 0
        except (TimeoutError, OSError, RuntimeError):
            pass
        # Send exactly once even if the observer is unavailable.
        deadline = time.monotonic() + requested
        await self.session.send_keys(keys, block=False, min_timeout_sec=0)
        remaining = deadline - time.monotonic()
        if armed and remaining > 0:
            # fc -ln prefixes a history entry with a tab and a space in Bash.
            expected = shlex.quote(ticket + "\n\t " + keys)
            # Bound the in-container poll as well as its controller. Expiration
            # leaves the actual terminal command running under the stock policy.
            poll = (
                f"for ((i=0;i<{math.ceil(remaining * 5)};i++)); do "
                f"if [[ -f {root}/result ]] && printf %s {expected} | cmp -s - {root}/result; "
                "then exit 0; fi; sleep .2; done; exit 1"
            )
            try:
                async with asyncio.timeout(remaining):
                    result = await self._exec("bash -c " + shlex.quote(poll))
                    if result.return_code == 0:
                        return "confirmed_prompt"
            except (TimeoutError, OSError, RuntimeError):
                pass
        await asyncio.sleep(max(0, deadline - time.monotonic()))
        return "requested_wait"
