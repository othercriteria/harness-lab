"""Trusted integration control for trials using authored reference solutions."""

import base64
import json
import shlex

from harness_lab.runtime.coding_agent import LocalModel


class ReferenceModel(LocalModel):
    """CPU integration control; explicitly not an evaluated model result."""

    def __init__(self, task, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Keep this trusted integration control within the same command cap as
        # evaluated models, including for larger multi-file references.
        self.commands = []
        metadata = json.loads((task / "task.json").read_text())
        pattern, check = {
            "javascript-release-selection": ("*.cjs", "node tests/public.cjs"),
            "antt-proof": ("*.antt", "antt check"),
        }.get(metadata.get("kind"), ("*.py", "python -m unittest discover -s tests"))
        for path in sorted((task / "private/reference").rglob(pattern)):
            relative = str(path.relative_to(task / "private/reference"))
            raw = path.read_bytes()
            for offset in range(0, max(1, len(raw)), 4000):
                encoded = base64.b64encode(raw[offset : offset + 4000]).decode()
                mode = "wb" if offset == 0 else "ab"
                code = (
                    "from pathlib import Path; import base64; "
                    f"p=Path({relative!r}); p.parent.mkdir(parents=True, exist_ok=True); "
                    f"p.open({mode!r}).write(base64.b64decode({encoded!r}))"
                )
                self.commands.append("python -c " + shlex.quote(code))
        self.commands.extend(
            [
                check,
                "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT",
            ]
        )

    def query(self, messages):
        command = self.commands[self.calls]
        self.calls += 1
        identifier = f"control-{self.calls}"
        if (
            self.limits.get("structured_finalization", False)
            and command == "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"
        ):
            from harness_lab.tools.finish_attempt import NAME, actions

            value = {
                "disposition": "submitted",
                "summary": "Trusted reference copied; public checks attempted.",
                "evidence": [],
                "unverified": [
                    "Reference control does not claim external verification."
                ],
                "blocker": None,
            }
            name = NAME
            message = {
                "role": "assistant",
                "content": "Trusted integration control",
                "tool_calls": [
                    {
                        "id": identifier,
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps(value)},
                    }
                ],
            }
            message["extra"] = {
                "cost": 0,
                "actions": actions(
                    message,
                    None,
                    self.history,
                    finish_reason="tool_calls",
                ),
            }
            return message
        return {
            "role": "assistant",
            "content": "Trusted integration control",
            "tool_calls": [
                {
                    "id": identifier,
                    "type": "function",
                    "function": {
                        "name": "bash",
                        "arguments": json.dumps({"command": command}),
                    },
                }
            ],
            "extra": {
                "cost": 0,
                "actions": [{"command": command, "tool_call_id": identifier}],
            },
        }
