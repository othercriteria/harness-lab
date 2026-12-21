"""Check Harbor Worker sampling selection across all admitted profiles."""

import json
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

profile = import_module("examples.harbor-terminus.worker_profile")


class WorkerInferenceSamplingTest(unittest.TestCase):
    def test_every_profile_two_invocations(self):
        servers = json.loads((profile.LAB / "configs/servers.json").read_bytes())
        for recipe in profile.MODEL_PROFILES:
            with self.subTest(profile=recipe):
                registered = servers[profile.VISION_PROFILES.get(recipe, recipe)][
                    "sampling"
                ]
                expect_temperature_only = (
                    recipe == profile.QWEN_PROFILE or "b12966" in recipe
                )
                for _ in range(2):  # warm and scored: independent invocations
                    limits = {"reasoning_budget_tokens": 128, "reasoning_deadline": 10}
                    result = profile.worker_inference(recipe, limits)
                    self.assertEqual(
                        limits.get("native_checkpoint_cap", False),
                        recipe == profile.DAISYROSE_MTP,
                    )
                    if expect_temperature_only:
                        self.assertEqual(result, {"temperature": 0.6})
                    else:
                        self.assertEqual(result, registered)

    def test_no_fallback_or_registry_override_of_request_fields(self):
        with self.assertRaisesRegex(ValueError, "Unsupported Harbor"):
            profile.worker_inference("unqualified", {})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "configs").mkdir()
            recipe = profile.SWIFT_DSPARK7_PROFILES[0]
            for field in ("seed", "messages", "max_tokens"):
                with self.subTest(field=field), patch.object(profile, "LAB", root):
                    (root / "configs/servers.json").write_text(
                        json.dumps({recipe: {"sampling": {field: 1}}})
                    )
                    with self.assertRaisesRegex(ValueError, field):
                        profile.worker_inference(
                            recipe,
                            {"reasoning_budget_tokens": 128, "reasoning_deadline": 10},
                        )
