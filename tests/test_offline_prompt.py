"""Exercise the real prompt builder in the locked Worker environment."""

import unittest

from harness_lab.runtime.trial import configure_agent


def system(workspace=None):
    return configure_agent(
        {"system_template": "", "instance_template": "{{task}}"},
        {"step_limit": 3, "agent_wall_seconds": 60, "task_wall_seconds": 120},
        "delegated-v1",
        harbor_workspace=workspace,
    )["system_template"]


class ConfigureAgentOfflinePromptTests(unittest.TestCase):
    def test_harbor_alias_and_offline_constraints(self):
        prompt = system("/app")
        self.assertIn("/workspace, an alias for /app", prompt)
        self.assertIn("Files and /tmp persist during the attempt", prompt)
        self.assertIn("unprivileged", prompt)
        self.assertIn("package downloads and system installs are unavailable", prompt)
        self.assertIn("preinstalled dependencies", prompt)
        self.assertIn("PIP_FIND_LINKS when configured", prompt)
        self.assertNotIn("/opt/wheels", prompt)
        self.assertIn("Only declared artifacts transfer to a fresh verifier", prompt)

    def test_harbor_default_workspace_has_no_alias(self):
        prompt = system("/workspace")
        self.assertNotIn("an alias for", prompt)
        self.assertIn("PIP_FIND_LINKS when configured", prompt)

    def test_native_boundary_unchanged(self):
        prompt = system()
        self.assertIn("There is no network or package installation", prompt)
        self.assertNotIn("PIP_FIND_LINKS", prompt)
        self.assertNotIn("declared artifacts", prompt)
