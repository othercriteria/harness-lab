"""Exercise schema composition with the real mini-SWE-agent imports."""

import json
import unittest

from harness_lab.context import checkpoint
from harness_lab.tools import finish_attempt, read_file, static_review, write_file


class ToolDefinitionTests(unittest.TestCase):
    def test_variants_are_independent_in_either_order(self):
        builders = [
            lambda: [checkpoint.tool()],
            lambda: [checkpoint.tool(shared=True)],
            lambda: [checkpoint.tool(shared=True, progress=True)],
            static_review.tools,
        ]
        expected = [json.dumps(build()) for build in builders]
        originals = [
            finish_attempt.TOOL,
            read_file.TOOL,
            write_file.TOOL,
            checkpoint.TOOL,
        ]
        before = json.dumps(originals)
        for index in [3, 2, 1, 0, 0, 1, 2, 3]:
            tools = builders[index]()
            self.assertEqual(json.dumps(tools), expected[index])
            for tool in tools:
                params = tool["function"]["parameters"]
                params["required"].append("extra")
                for field in params["properties"].values():
                    field.clear()
        self.assertEqual(json.dumps(originals), before)

    def test_checkpoint_and_static_review_contracts(self):
        for shared, progress, keys in [
            (False, False, ["summary"]),
            (True, False, ["summary", "evidence"]),
            (True, True, ["summary", "progress"]),
        ]:
            params = checkpoint.tool(shared, progress=progress)["function"][
                "parameters"
            ]
            self.assertEqual(list(params["properties"]), keys)
            self.assertEqual(params["required"], keys if progress else ["summary"])
            if shared:
                props = params["properties"]
                if progress:
                    props = props["progress"]["properties"]
                field = props["evidence"]
                original = finish_attempt.TOOL["function"]["parameters"]["properties"][
                    "evidence"
                ]
                self.assertEqual(
                    field | {"description": original["description"]}, original
                )
                self.assertIsNot(field["items"], original["items"])
        with self.assertRaises(ValueError):
            checkpoint.tool(progress=True)
        finish, read, write = static_review.tools()
        self.assertEqual(finish, finish_attempt.TOOL)
        self.assertEqual(read, read_file.TOOL)
        params = write["function"]["parameters"]
        self.assertEqual(params["required"], ["path", "content"])
        self.assertEqual(params["properties"]["path"]["enum"], ["review.json"])
        self.assertNotIn(
            "enum", write_file.TOOL["function"]["parameters"]["properties"]["path"]
        )
