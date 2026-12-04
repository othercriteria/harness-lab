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

    def test_merger_verifier_recognizes_only_its_declared_installer(self):
        extra = prepare.TASKS["multi-source-data-merger"]["verifier_extra"]
        self.assertEqual(extra, ["pandas==2.3.3", "pyarrow==22.0.0"])
        bootstrap = (
            "# Install curl\napt-get update\napt-get install -y curl\n\n"
            "# Install uv\ncurl -LsSf https://astral.sh/uv/0.9.5/install.sh | sh\n"
            "\nsource $HOME/.local/bin/env\n"
        )
        launcher = " \\\n  ".join(
            [
                "uvx",
                "-p 3.13",
                "-w pytest==8.4.1",
                "-w pandas==2.3.3",
                "-w pyarrow==22.0.0",
                "-w pytest-json-ctrf==0.3.5",
                "pytest",
            ]
        )
        script = bootstrap + launcher + " /tests/test_outputs.py -rA\n"
        self.assertEqual(
            prepare.offline_verifier(script, extra),
            "/usr/local/bin/python3.13 -m pytest /tests/test_outputs.py -rA\n",
        )
        with self.assertRaises(ValueError):
            prepare.offline_verifier(script)
        with self.assertRaises(ValueError):
            prepare.offline_verifier(
                script.replace("pyarrow==22", "pyarrow==23"), extra
            )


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


class HarborBudgetTests(unittest.TestCase):
    def test_runner_specific_overrides(self):
        profile = import_module("examples.harbor-terminus.worker_profile")
        self.assertEqual(
            profile.budget_arguments("worker", 131072, None),
            ["--worker-total-tokens", "131072"],
        )
        self.assertEqual(
            profile.budget_arguments("pi", None, 2048),
            ["--pi-reasoning-tokens", "2048"],
        )
        self.assertEqual(
            profile.budget_arguments("pi", None, 0), ["--pi-reasoning-tokens", "0"]
        )
        self.assertEqual(profile.budget_arguments("terminus-2", None, None), [])
        for runner, total, reasoning in (
            ("worker", None, 2048),
            ("pi", 131072, None),
            ("pi", None, -1),
        ):
            with self.assertRaises(ValueError):
                profile.budget_arguments(runner, total, reasoning)

    def test_pi_sampling_retains_each_models_default(self):
        pi = import_module("examples.harbor-terminus.pi_runner")
        self.assertNotIn("reasoning_budget_tokens", pi.qwen_sampling(42, False))
        self.assertEqual(pi.qwen_sampling(42, True)["reasoning_budget_tokens"], 2048)
        self.assertEqual(
            pi.qwen_sampling(42, False, 2048)["reasoning_budget_tokens"], 2048
        )
