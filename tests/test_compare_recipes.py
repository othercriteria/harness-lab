"""Exercise recipe transfer against the checked-in pins without a model store."""

import io
import re
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from harness_lab.delegation import compare
from harness_lab.delegation.package import (
    PROJECT,
    catalog,
    delegated_limits,
    pinned_inputs,
    profile_dependencies,
)
from harness_lab.delegation.receipt import read


class RecipeComparisonTests(unittest.TestCase):
    def report(self, **kwargs):
        with redirect_stdout(io.StringIO()) as output:
            code = compare.report(PROJECT, **kwargs)
        return code, output.getvalue()

    def test_visual_rung_does_not_match_text_only_server(self):
        code, text = self.report(task="status-board-visual")
        self.assertEqual(code, 0)
        self.assertIn("Exact server matches (0)", text)
        self.assertIn("server.projector_artifact", text)
        self.assertIn("protocol.view_image true -> <unset>", text)

    def test_all_migration_rows_preserve_registered_settings(self):
        doc = (PROJECT / "docs/delegate-preparation.md").read_text()
        table = dict(re.findall(r"^\| `([\w-]+)` \| `([\w-]+)` \|$", doc, re.M))
        history = read(PROJECT / "configs/frontier-practical-recipes-v1.json")[
            "recipes"
        ]
        by_id = {r["id"]: r for r in catalog(PROJECT)}
        self.assertEqual(set(table), {r["task"] for r in history})

        def settings(row):
            server, template, freeze = pinned_inputs(PROJECT, row)
            return (
                row["profile"],
                server,
                delegated_limits(template, 300, 15),
                profile_dependencies(freeze, server),
            )

        for row in history:
            with self.subTest(task=row["task"]):
                active = by_id[table[row["task"]]].copy()
                # Check the original migration independently of later runtime
                # upgrades, then compare both under the shared current pin.
                pin = active.pop("mini_runtime")
                self.assertEqual(settings(row), settings(active))
                self.assertEqual(
                    settings(row | {"mini_runtime": pin}),
                    settings(by_id[table[row["task"]]]),
                )

    def test_server_equality_uses_pinned_values_even_if_names_agree_or_differ(self):
        recipe = catalog(PROJECT)[0]
        name = recipe["profile"]
        server = read(PROJECT / "configs/servers.json")[name]
        changed = server | {"sampling": server["sampling"] | {"temperature": 0.123}}
        with (
            patch.object(compare, "catalog", return_value=[recipe]),
            patch.object(
                compare, "read", return_value={name: changed, "alias": server}
            ),
        ):
            code, text = self.report(profile=name)
            self.assertEqual(code, 0)
            self.assertIn("Exact server matches (0)", text)
            self.assertIn("server.sampling.temperature 0.123 ->", text)
            code, text = self.report(profile="alias")
            self.assertEqual(code, 0)
            self.assertIn("Exact server matches (1)", text)
            self.assertIn("Server comparison only", text)

    def test_unresolvable_pins_do_not_hide_valid_matches(self):
        row = catalog(PROJECT)[0]
        for key in ("server_config_sha256", "protocol_sha256", "runtime_freeze_sha256"):
            stale = row | {"id": "broken", key: "0" * 64}
            with (
                self.subTest(key=key),
                patch.object(compare, "catalog", return_value=[row, stale]),
            ):
                code, text = self.report(profile=row["profile"])
                self.assertEqual(code, 1)
                self.assertIn("Exact server matches (1)", text)
                self.assertIn("recipe_id=broken: Recipe input changed", text)

    def test_duplicate_selector_is_not_a_choice(self):
        row = catalog(PROJECT)[0]
        with patch.object(compare, "catalog", return_value=[row, row]):
            code, text = self.report(profile=row["profile"])
        self.assertEqual(code, 1)
        self.assertIn("Exact server matches (0)", text)
        self.assertIn("ambiguous selector", text)

    def test_overlong_rung_compares_policy_without_promising_budget(self):
        code, text = self.report(task="git-config-backport-dual-public-tests")
        self.assertEqual(code, 0)
        self.assertIn("Budget cannot transfer", text)
        self.assertIn("protocol.step_limit 64 -> 128", text)
