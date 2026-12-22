"""The client container is untrusted. Accept only text chat and task Bash."""

import http.client
import json
import re
import time
from pathlib import Path

from pi_runner import docker_tool
from worker_profile import model_name, registered_profile

HERE = Path(__file__).resolve().parent
OPEN_CODE = json.loads((HERE / "opencode.json").read_bytes())
(DSPY,) = re.findall(r"(?m)^dspy==([^\s]+)", (HERE / "requirements.txt").read_text())
VERSIONS = {
    "oc1": OPEN_CODE["o1"]["version"],
    "oc2": OPEN_CODE["o2"]["version"],
    "rlm": DSPY,
}
PROBE = "pwd; id -u; test ! -e /tests && test ! -e /solution && echo isolated"
RLM_PROBE = (
    "for cmd in cat mkdir dirname ls find head grep; do "
    'command -v "$cmd" >/dev/null || exit 127; done; ' + PROBE
)
TREE = "find . -maxdepth 3 -type f | head -200"


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj))
    tmp.replace(path)


def payload(data, runner, profile, seed, *, first=True):
    model = model_name(profile)
    if data["model"] != model:
        raise ValueError("Unexpected client model")
    messages = data["messages"]
    if not isinstance(messages, list) or not messages:
        raise ValueError("Expected messages")
    for msg in messages:
        if msg["role"] not in ("system", "user", "assistant", "tool") or not isinstance(
            msg.get("content"), (str, type(None))
        ):
            raise ValueError("Expected text-only chat")
        if msg.keys() - {
            "role",
            "content",
            "tool_calls",
            "tool_call_id",
            "reasoning_content",
            "name",
        }:
            raise ValueError("Unexpected message fields")
    body = dict(
        messages=messages,
        model=model,
        seed=seed,
        **registered_profile(profile)["sampling"],
    )
    tools = data.get("tools", [])
    if tools:
        if runner == "rlm" or [t["function"]["name"] for t in tools] != ["task_bash"]:
            raise ValueError("Unexpected client tools")
        function = tools[0]["function"]
        if (
            function["parameters"]
            != {
                "type": "object",
                "properties": {"command": {"type": "string"}},
                "required": ["command"],
                "additionalProperties": False,
            }
            or tools[0]["type"] != "function"
        ):
            raise ValueError("Unexpected Bash schema")
        body["tools"] = tools
    elif runner != "rlm" and first:
        raise ValueError("Missing task MCP tool")
    requested = data.get("max_completion_tokens", data.get("max_tokens"))
    if type(requested) is not int or requested < 1:
        raise ValueError("Invalid token budget")
    body["max_tokens"] = min(requested, 16384)
    return body


def complete(origin, body, dest, seq, seconds):
    m = re.fullmatch(r"http://127[.]0[.]0[.]1:(\d+)", origin)
    if not m or seconds <= 0:
        raise ValueError("Expected a live local model endpoint")
    save(dest / f"request-{seq}.json", body)
    conn = http.client.HTTPConnection("127.0.0.1", int(m[1]), timeout=seconds)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        raw = response.read(8 * 1024 * 1024 + 1)
        (dest / f"response-{seq}.bin").write_bytes(raw)
        if response.status != 200 or len(raw) > 8 * 1024 * 1024:
            raise RuntimeError(f"Client model response rejected ({response.status})")
        return json.loads(raw)
    finally:
        conn.close()


def scripted(runner, body, n):
    message = dict(role="assistant", content="Control complete")
    if runner == "rlm":
        if n == 1:
            message["content"] = (
                f"<plan>\nCheck workspace\n</plan>\n<code>\nprint(exec_command({RLM_PROBE!r}))\n"
                'answers=llm_query_batched(["one","two"])\n'
                'assert answers == ["one","two"]\n'
                'SUBMIT(solution="Control complete")\n</code>'
            )
        elif n in (2, 3) and body["messages"][-1]["content"] in ("one", "two"):
            message["content"] = body["messages"][-1]["content"]
        else:
            raise ValueError("Unexpected RLM control subquery")
    elif n == 1:
        message.update(
            content=None,
            tool_calls=[
                dict(
                    type="function",
                    id="call_test",
                    function=dict(
                        name="task_bash", arguments=json.dumps(dict(command=PROBE))
                    ),
                )
            ],
        )
    elif n != 2 or "isolated" not in body["messages"][-1]["content"]:
        raise ValueError("Missing control observation")
    return dict(
        id="chatcmpl-control",
        model=body["model"],
        created=1790000000,
        object="chat.completion",
        choices=[
            dict(
                index=0,
                message=message,
                finish_reason="tool_calls" if message.get("tool_calls") else "stop",
            )
        ],
        usage=dict(completion_tokens=0, prompt_tokens=0, total_tokens=0),
    )


class Relay:
    def __init__(self, agent, cid, instruction):
        self.agent = agent
        self.cid = cid
        self.dest = agent.logs_dir / agent.client
        self.dest.mkdir()
        self.calls = self.tools = self.inputs = self.outputs = 0
        self.deadline = time.monotonic() + agent.budget_seconds
        self.steps = [dict(step_id=1, source="user", message=instruction)]
        self.trajectory = dict(
            schema_version="ATIF-v1.7",
            session_id=agent.logs_dir.parent.name,
            agent=dict(
                name=agent.name(), version=agent.version(), model_name=agent.model_name
            ),
            steps=self.steps,
            notes="Lab relay projection. Tool steps show actual workspace commands. Model calls include any subqueries.",
        )
        self.last = None

    def record(self, **step):
        self.steps.append(dict(step_id=len(self.steps) + 1, source="agent", **step))
        self.trajectory["final_metrics"] = dict(
            total_prompt_tokens=self.inputs,
            total_completion_tokens=self.outputs,
            total_steps=len(self.steps),
        )
        save(self.dest.parent / "trajectory.json", self.trajectory)

    def chat(self, data):
        a = self.agent
        if self.calls >= a.request_limit:
            raise RuntimeError("Client request limit")
        self.calls += 1
        seq = f"{self.calls:03d}"
        save(self.dest / f"client-{seq}.json", data)
        body = payload(data, a.client, a.worker_profile, a.seed, first=self.calls == 1)
        if a.control:
            save(self.dest / f"request-{seq}.json", body)
            reply = scripted(a.client, body, self.calls)
        else:
            reply = complete(
                a.endpoint, body, self.dest, seq, self.deadline - time.monotonic()
            )
        usage = reply["usage"]
        self.inputs += usage["prompt_tokens"]
        self.outputs += usage["completion_tokens"]
        self.last = reply["choices"][0]
        msg = self.last["message"]
        self.record(
            message=msg.get("content") or json.dumps(msg.get("tool_calls", [])),
            reasoning_content=msg.get("reasoning_content"),
            model_name=body["model"],
            metrics=dict(
                prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"],
            ),
            extra=dict(request=seq, finish_reason=self.last["finish_reason"]),
        )
        return reply

    def shell(self, command):
        if (
            not isinstance(command, str)
            or not 0 < len(command.encode()) <= 32768
            or self.tools >= self.agent.tool_limit
        ):
            raise ValueError("Invalid command or task tool limit")
        if self.agent.control:
            expected = (TREE, RLM_PROBE) if self.agent.client == "rlm" else (PROBE,)
            if self.tools >= len(expected) or command != expected[self.tools]:
                raise ValueError("Unexpected scripted command")
        seconds = min(30, int(self.deadline - time.monotonic()) - 1)
        if seconds < 1:
            raise TimeoutError("Client deadline")
        self.tools += 1
        call = f"tool-{self.tools:03d}"
        save(self.dest / f"{call}.request.json", dict(command=command, timeout=seconds))
        packet = docker_tool(self.cid, command, seconds)
        save(self.dest / f"{call}.result.json", packet)
        text = packet["stdout"] + packet["stderr"]
        if packet.get("stopped_by") or packet["returncode"]:
            text += f"\n[exit: {packet.get('stopped_by') or packet['returncode']}]"
        if (
            self.agent.control
            and command != TREE
            and text.splitlines()[-2:] != ["10001", "isolated"]
        ):
            raise ValueError("Unexpected workspace identity, boundary or missing command")
        self.record(
            message="Task Bash",
            tool_calls=[
                dict(
                    tool_call_id=call,
                    function_name="bash",
                    arguments=dict(command=command),
                )
            ],
            observation=dict(results=[dict(source_call_id=call, content=text)]),
        )
        return text

    def finish(self, final):
        if (
            not self.last
            or not self.tools
            or not isinstance(final, str)
            or not final.strip()
        ):
            raise RuntimeError("Missing final response or task interaction")
        if self.agent.control and self.tools != (
            2 if self.agent.client == "rlm" else 1
        ):
            raise RuntimeError("Scripted tool exchange incomplete")
        if self.agent.control and (
            self.calls != (3 if self.agent.client == "rlm" else 2)
            or final != "Control complete"
        ):
            raise RuntimeError("Scripted client did not finish cleanly")
        if self.agent.client == "rlm":
            self.record(message=final, extra=dict(rlm_solution=True))
        elif (
            self.last["finish_reason"] != "stop"
            or final.strip() != (self.last["message"].get("content") or "").strip()
        ):
            self.record(message=final, extra=dict(cli_final=True))
        save(
            self.dest / "outcome.json",
            dict(
                calls=self.calls,
                tools=self.tools,
                input_tokens=self.inputs,
                output_tokens=self.outputs,
                final=final,
            ),
        )
