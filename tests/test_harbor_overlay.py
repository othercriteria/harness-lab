"""Offline preparation keeps upstream grading and task budgets intact."""

import tomllib
import unittest
from importlib import import_module

prepare = import_module("examples.harbor-terminus.prepare")


class HarborOverlayTests(unittest.TestCase):
    def test_only_environment_changes_in_legacy_task(self):
        manifest = """artifacts = []
[agent]
timeout_sec = 900
[verifier]
timeout_sec = 321
[environment]
docker_image = "alexgshaw/raman-fitting:20251031"
allow_internet = true
"""
        result = tomllib.loads(
            prepare.offline_manifest(manifest, "raman-fitting", "wheelhouse-1")
        )
        self.assertEqual(result["artifacts"], [])
        self.assertEqual(result["agent"]["timeout_sec"], 900)
        self.assertEqual(result["verifier"]["timeout_sec"], 321)
        for role, env in (
            ("agent", result["environment"]),
            ("verifier", result["verifier"]["environment"]),
        ):
            self.assertFalse(env["allow_internet"])
            self.assertEqual(
                env["docker_image"], f"harness078/raman-fitting-{role}:wheelhouse-1"
            )
        with self.assertRaises(ValueError):
            prepare.offline_manifest(
                manifest + "\n[verifier.environment]\n", "raman-fitting"
            )

    def test_keep_task_setup_assertions_and_reward(self):
        bootstrap = """# Install curl
apt-get update
apt-get install -y curl

# Install uv
curl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh
source $HOME/.local/bin/env
"""
        launcher = " \\\n  ".join(
            [
                "uvx",
                "-p 3.13",
                "-w pytest==8.4.1",
                "-w pytest-json-ctrf==0.3.5",
                "pytest",
            ]
        )
        setup = "cp /tests/test.py /app/test.py\n"
        grading = " /tests/test_outputs.py -rA\necho $? > /logs/verifier/grade\n"
        original = bootstrap + setup + launcher + grading
        self.assertEqual(
            prepare.offline_verifier(original),
            setup + "/usr/local/bin/python3.13 -m pytest" + grading,
        )
        with self.assertRaises(ValueError):
            prepare.offline_verifier(original.replace("8.4.1", "9.0.0"))


class PiRequestTests(unittest.TestCase):
    def test_native_agent_then_tool_free_compaction(self):
        pi = import_module("examples.harbor-terminus.pi_runner")
        opts = dict(model="test", sampling={"seed": 42}, warm=False, max_tokens=8192)
        data = {
            "model": "test",
            "tools": [{"function": {"name": name}} for name in sorted(pi.TOOLS)],
        }
        self.assertEqual(pi.model_request(data, first=True, **opts)["max_tokens"], 8192)
        summary = {"model": "test", "max_completion_tokens": 300}
        payload = pi.model_request(summary, first=False, **opts)
        self.assertNotIn("tools", payload)
        self.assertNotIn("max_completion_tokens", payload)
        self.assertEqual((payload["max_tokens"], payload["seed"]), (300, 42))
        with self.assertRaises(ValueError):
            pi.model_request(summary, first=True, **opts)
        with self.assertRaises(ValueError):
            pi.model_request(
                {**data, "tools": [{"function": {"name": "extra"}}]},
                first=False,
                **opts,
            )
