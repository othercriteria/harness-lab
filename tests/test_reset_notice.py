import unittest

from harness_lab.context import json_text
from harness_lab.context.reset_notice import (
    CHECKPOINT_HINT_PREFIX,
    REVIEW_INSTRUCTION,
    build_notice,
    checkpoint_hint,
)


def build(**overrides):
    kwargs = {
        "sequence": 2,
        "max_resets": 12,
        "message_count": 7,
        "remaining": {"tool_calls": 3, "agent_seconds": 12.5},
        "facts": None,
        "review": False,
        "checkpoint": None,
        "evidence_suffix": "",
        "reference": None,
    }
    kwargs.update(overrides)
    return build_notice(**kwargs)


class ResetNoticeTests(unittest.TestCase):
    def test_ordinary_notice(self):
        notice = build()
        self.assertEqual(notice["role"], "user")
        self.assertTrue(
            notice["content"].startswith(
                "Context reset 2 of 12. Continue the same task"
            )
        )
        self.assertIn(
            "through m0007 are read-only at /history/manifest.json.", notice["content"]
        )
        self.assertIn(
            "using bash to read the manifest and referenced files.", notice["content"]
        )
        # remaining rendered with sort_keys
        self.assertIn('{"agent_seconds": 12.5, "tool_calls": 3}', notice["content"])
        self.assertNotIn("Harness-recorded", notice["content"])
        self.assertNotIn("Agent-authored checkpoint", notice["content"])
        self.assertNotIn(REVIEW_INSTRUCTION, notice["content"])
        self.assertNotIn(CHECKPOINT_HINT_PREFIX, notice["content"])

    def test_ordinary_ignores_evidence_suffix_without_checkpoint(self):
        notice = build(evidence_suffix="\nEvidence: should-not-appear")
        self.assertNotIn("should-not-appear", notice["content"])

    def test_review_and_facts_ordering(self):
        notice = build(review=True, facts={"b": "caf\u00e9", "a": 1})
        content = notice["content"]
        self.assertTrue(content.endswith(REVIEW_INSTRUCTION))
        facts_at = content.index("\nHarness-recorded file/check facts:\n")
        self.assertIn(json_text.encoded({"b": "caf\u00e9", "a": 1}), content)
        self.assertLess(facts_at, content.index(REVIEW_INSTRUCTION))
        # json_text.encoded is compact and ASCII-escaped
        self.assertIn(r'"caf\u00e9"', content)

    def test_empty_facts_dict_is_included(self):
        self.assertIn(
            "\nHarness-recorded file/check facts:\n{}", build(facts={})["content"]
        )

    def test_cited_checkpoint(self):
        checkpoint = {"summary": 'caf\u00e9 "quoted"', "n": 1}
        notice = build(
            checkpoint=checkpoint,
            evidence_suffix="\nEvidence: o0001",
        )
        content = notice["content"]
        header_at = content.index("\nAgent-authored checkpoint follows")
        # ensure_ascii=False: unicode literal, quote escaped by json.dumps
        self.assertIn('{"summary": "caf\u00e9 \\"quoted\\"", "n": 1}', content)
        self.assertLess(header_at, content.index('{"summary"'))
        self.assertLess(content.index('{"summary"'), content.index("\nEvidence: o0001"))
        self.assertNotIn(CHECKPOINT_HINT_PREFIX, content)

    def test_checkpoint_without_evidence_suffix(self):
        notice = build(checkpoint={"summary": "s"})
        self.assertTrue(notice["content"].endswith('{"summary": "s"}'))

    def test_fallback_reference_without_checkpoint(self):
        reference = {"reset": 3, "message": "m0010", "later_tool_results": 0}
        notice = build(evidence_suffix="\nEvidence: ignored", reference=reference)
        content = notice["content"]
        self.assertNotIn("Agent-authored checkpoint", content)
        self.assertNotIn("ignored", content)
        self.assertTrue(content.endswith(checkpoint_hint(reference)))
        self.assertIn("through m0007 are read-only under /history/.", content)
        self.assertIn("only as needed, using bash.", content)
        self.assertIn(
            "from reset 3 is in /history/m0010.json (0 later tool results).", content
        )
