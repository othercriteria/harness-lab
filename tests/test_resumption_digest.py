"""Standard-library tests for resumption_digest.build.

Uses temporary real start/current workspaces and the actual snapshot/identity
logic from run_checks; no shell commands, services, or Git are involved.
"""

import os
import tempfile
import unittest
from unittest import mock

from harness_lab.context import resumption_digest
from harness_lab.context.json_text import encoded
from harness_lab.context.resumption_digest import MAX_BYTES, MAX_FILES, build
from harness_lab.tools.run_checks import identity, snapshot

# "inner original\n" and "inner modified\n" are the same byte length, so a
# same-size edit keeps entries/byte counts identical while changing content.
INNER_ORIGINAL = b"inner original\n"
INNER_MODIFIED = b"inner modified\n"
OUTER_ORIGINAL = b"outer original\n"
OUTER_MODIFIED = b"outer modified\n"


class History:
    """Minimal stand-in for the recorded-check history that build() reads."""

    def __init__(self):
        self.records = {}


def write(path, data):
    with open(path, "wb") as stream:
        stream.write(data)


def record(observation_id, check_id, cwd, after):
    """Shape of a recorded run_checks entry as consumed by build()."""
    return {
        "id": observation_id,
        "command": "python -B -S -m unittest discover -s tests",
        "returncode": 0,
        "originally_truncated": False,
        "check_record": {"id": check_id, "cwd": cwd, "after": after},
    }


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.start = os.path.join(tmp.name, "start")
        self.current = os.path.join(tmp.name, "current")
        for root in (self.start, self.current):
            os.makedirs(os.path.join(root, "checked"))
            write(os.path.join(root, "outer.txt"), OUTER_ORIGINAL)
            write(os.path.join(root, "checked", "inner.txt"), INNER_ORIGINAL)
        self.history = History()
        # A passing check recorded at task start, scoped to the subdirectory:
        # its after-snapshot is the real identity of that subdirectory then.
        self.after = snapshot(self.current, "checked")
        self.history.records["o0001"] = record("o0001", "c0001", "checked", self.after)

    def digest(self):
        return build(self.start, self.current, self.history)

    def check_entry(self, digest):
        self.assertEqual(len(digest["recent_checks"]), 1)
        self.assertEqual(digest["recent_checks_omitted"], 0)
        return digest["recent_checks"][0]

    def test_edit_hints_never_claim_current_bytes_or_evict_existing_checks(self):
        hint = resumption_digest.with_recent_edits
        self.history.edit_calls = {
            f"o{i:04d}": ("edit_file", "outer.txt") for i in range(2, 6)
        }
        captured = self.digest()
        self.assertIs(hint(captured, self.history, 1), captured)
        unavailable = build(None, self.current, self.history)
        self.assertIs(hint(unavailable, self.history, 5), unavailable)
        self.assertEqual(len(hint(unavailable, self.history, 3)["recent_edit_calls"]), 2)
        before = hint(unavailable, self.history, 1)
        self.assertEqual(len(before["recent_edit_calls"]), 3)
        self.assertIn("replace or delete", before["recent_edit_scope"])
        os.remove(os.path.join(self.current, "outer.txt"))
        self.assertEqual(hint(build(None, self.current, self.history), self.history, 1), before)
        write(os.path.join(self.current, "outer.txt"), b"replacement")
        self.assertEqual(hint(build(None, self.current, self.history), self.history, 1), before)
        self.history.edit_calls["o0006"] = ("write_file", "../" + "🔥" * 500)
        newest = hint(unavailable, self.history, 1)["recent_edit_calls"][0]
        self.assertTrue(newest["clipped"])
        with mock.patch.object(resumption_digest, "MAX_BYTES", len(encoded(unavailable))):
            self.assertIs(hint(unavailable, self.history, 1), unavailable)

    def test_passing_check_scoped_to_subdirectory(self):
        digest = self.digest()
        entry = self.check_entry(digest)
        self.assertEqual(
            (entry["observation_id"], entry["check_id"]), ("o0001", "c0001")
        )
        self.assertEqual(entry["cwd"], "checked")
        self.assertEqual(entry["returncode"], 0)
        self.assertEqual(entry["output_truncated"], False)
        self.assertIs(entry["current_files_match_after_check"], True)
        # No .git in the temporary workspaces: the Git comparison is
        # unavailable, not a measured mismatch.
        self.assertIsNone(entry["current_head_matches_observed_after_check"])
        # No task-start drift yet, and the observable output stays in bound.
        self.assertEqual(digest["file_comparison"], "captured")
        self.assertEqual(digest["changed_files"], [])
        self.assertEqual(digest["changed_files_total"], 0)
        self.assertEqual(digest["changed_files_omitted"], 0)
        self.assertLessEqual(len(encoded(digest).encode()), MAX_BYTES)

    def test_outside_edit_keeps_check_matching(self):
        # Editing outside the checked directory changes the task-start delta,
        # but the subdirectory identity is untouched, so the check still
        # matches.
        write(os.path.join(self.current, "outer.txt"), OUTER_MODIFIED)
        digest = self.digest()
        entry = self.check_entry(digest)
        self.assertIs(entry["current_files_match_after_check"], True)
        self.assertEqual(
            digest["changed_files"],
            [
                {
                    "path": "outer.txt",
                    "path_clipped": False,
                    "change": "modified_from_start",
                }
            ],
        )
        self.assertEqual(digest["changed_files_total"], 1)
        # The whole-workspace tree moved, while the check's subdirectory did
        # not.
        self.assertNotEqual(
            digest["current_tree_sha256"], snapshot(self.start, ".")["tree_sha256"]
        )
        self.assertEqual(
            identity(self.current, "checked")["tree_sha256"],
            self.after["tree_sha256"],
        )
        self.assertLessEqual(len(encoded(digest).encode()), MAX_BYTES)

    def test_same_size_edit_inside_stales_check(self):
        # A same-size edit inside the checked directory leaves entries and
        # byte counts identical, but the content hash moves, so the same
        # passing check is now a measured mismatch: False, not None.
        self.assertEqual(len(INNER_ORIGINAL), len(INNER_MODIFIED))
        write(os.path.join(self.current, "checked", "inner.txt"), INNER_MODIFIED)
        now = identity(self.current, "checked")
        self.assertEqual(now["status"], "captured")
        self.assertEqual(now["entries"], self.after["entries"])
        self.assertEqual(now["bytes"], self.after["bytes"])
        self.assertNotEqual(now["tree_sha256"], self.after["tree_sha256"])
        digest = self.digest()
        entry = self.check_entry(digest)
        self.assertIs(entry["current_files_match_after_check"], False)
        self.assertIsNone(entry["current_head_matches_observed_after_check"])

    def test_unavailable_identity_is_none_not_false(self):
        # Removing the checked directory makes the current identity
        # unavailable; the same record then reports None, which is distinct
        # from the measured mismatch False above.
        os.remove(os.path.join(self.current, "checked", "inner.txt"))
        os.rmdir(os.path.join(self.current, "checked"))
        self.assertEqual(identity(self.current, "checked"), {"status": "unavailable", "reason": "Missing path"})
        digest = self.digest()
        entry = self.check_entry(digest)
        self.assertIsNone(entry["current_files_match_after_check"])
        # The task-start delta reports the removal explicitly.
        self.assertIn(
            {
                "path": "checked/inner.txt",
                "path_clipped": False,
                "change": "removed_since_start",
            },
            digest["changed_files"],
        )
        self.assertLessEqual(len(encoded(digest).encode()), MAX_BYTES)

    def test_unavailable_start_marks_comparison_unavailable(self):
        # Without a task-start snapshot the comparison is unavailable, and no
        # changed files are implied.
        digest = build(None, self.current, self.history)
        self.assertEqual(digest["file_comparison"], "unavailable")
        self.assertNotIn("changed_files_total", digest)
        self.assertEqual(digest["changed_files"], [])
        self.assertEqual(digest["changed_files_omitted"], 0)
        # The recorded check is still evaluated against the current tree.
        self.assertTrue(self.check_entry(digest)["current_files_match_after_check"])

    def test_digest_byte_limit_counts_evictions_below_the_file_count_limit(self):
        names = [f"{i:02}-" + "é" * 95 for i in range(MAX_FILES - 1)]
        for name in names:
            write(os.path.join(self.current, name), b"x")
        digest = self.digest()
        shown = digest["changed_files"]
        self.assertEqual(digest["changed_files_total"], len(names))
        self.assertGreater(len(shown), 0)
        self.assertLess(len(shown), len(names))
        self.assertEqual(digest["changed_files_omitted"], len(names) - len(shown))
        self.assertLessEqual(len(encoded(digest).encode()), MAX_BYTES)
        self.assertTrue(all(entry["path_clipped"] for entry in shown))

    def test_omitted_changes_reconcile_with_actual_count(self):
        # More changed files than MAX_FILES forces the bounded digest to omit
        # some; the reported omission reconciles with the actual change count.
        for index in range(MAX_FILES + 1):
            write(os.path.join(self.current, f"extra{index:02d}.txt"), b"x")
        digest = self.digest()
        self.assertEqual(digest["file_comparison"], "captured")
        self.assertEqual(digest["changed_files_total"], MAX_FILES + 1)
        self.assertGreater(digest["changed_files_omitted"], 0)
        self.assertEqual(len(digest["changed_files"]), MAX_FILES)
        self.assertEqual(
            len(digest["changed_files"]) + digest["changed_files_omitted"],
            digest["changed_files_total"],
        )
        # Omitted paths are exactly the lexicographically last ones, and the
        # kept entries are the actual per-file facts, not placeholders.
        kept_paths = [entry["path"] for entry in digest["changed_files"]]
        self.assertEqual(
            kept_paths,
            sorted(f"extra{i:02d}.txt" for i in range(MAX_FILES + 1))[:MAX_FILES],
        )
        self.assertTrue(
            all(
                entry["change"] == "added_since_start"
                and entry["path_clipped"] is False
                for entry in digest["changed_files"]
            )
        )
        # Observable output stays within the size bound.
        self.assertLessEqual(len(encoded(digest).encode()), MAX_BYTES)

    def digest_with_path(self, name):
        write(os.path.join(self.current, name), b"x")
        digest = self.digest()
        self.assertEqual(len(digest["changed_files"]), 1)
        return digest["changed_files"][0]

    def test_quote_boundary_clips_and_flags(self):
        # 127 quotes encode to exactly 256 bytes (127*2 + 2 quotes); one more
        # would overflow, so the prefix is 127 quotes and the flag is set.
        entry = self.digest_with_path('"' * 128)
        self.assertEqual(entry["path"], '"' * 127)
        self.assertIs(entry["path_clipped"], True)

    def test_check_previews_keep_their_own_clipping_flags(self):
        item = self.history.records["o0001"]
        # 127 quotes fill 256 encoded bytes. One ASCII character needs byte 257.
        item["command"] = '"' * 127 + "x"
        item["check_record"]["exception_info"] = "é" * 42 + "ab"
        entry = self.check_entry(self.digest())
        self.assertEqual(entry["command"], '"' * 127)
        self.assertIs(entry["command_clipped"], True)
        self.assertEqual(entry["exception_info"], "é" * 42 + "ab")
        self.assertIs(entry["exception_info_clipped"], False)
        self.assertEqual(entry["cwd"], "checked")
        self.assertIs(entry["cwd_clipped"], False)

    def test_clipped_cwd_still_checks_the_full_directory(self):
        # The name fits on disk, but only 42 of the 43 JSON escapes fit.
        cwd = "é" * 43
        os.mkdir(os.path.join(self.current, cwd))
        after = snapshot(self.current, cwd)
        self.history.records["o0001"] = record("o0001", "c0001", cwd, after)
        entry = self.check_entry(self.digest())
        self.assertEqual(entry["cwd"], "é" * 42)
        self.assertIs(entry["cwd_clipped"], True)
        self.assertIs(entry["current_files_match_after_check"], True)

    def history_with_checks(self):
        self.history.records.clear()
        for index in range(1, 6):
            key = f"o{index}"
            self.history.records[key] = record(key, f"c{index}", "checked", self.after)
            if index == 4:
                self.history.records["note"] = {"id": "note", "command": "ls"}

    def assert_checks(self, digest, ids, omitted):
        self.assertEqual([row["check_id"] for row in digest["recent_checks"]], ids)
        self.assertEqual(digest["recent_checks_omitted"], omitted)

    def test_exception_preview_clips_independently_of_command(self):
        item = self.history.records["o0001"]
        item["command"] = "python -m unittest tests.test_x"
        # 127 quotes encode to exactly 256 bytes (127*2 + 2 quotes); the
        # 128th would overflow, so the preview stops at 127.
        item["check_record"]["exception_info"] = '"' * 128
        entry = self.check_entry(self.digest())
        self.assertEqual(entry["exception_info"], '"' * 127)
        self.assertIs(entry["exception_info_clipped"], True)
        self.assertEqual(entry["command"], "python -m unittest tests.test_x")
        self.assertIs(entry["command_clipped"], False)

    def test_byte_pressure_evicts_files_before_checks(self):
        self.history_with_checks()
        no_files = self.digest()
        self.assert_checks(no_files, ["c3", "c4", "c5"], 2)
        for name in ("aaa.txt", "zzz.txt"):
            write(os.path.join(self.current, name), b"x")
        baseline = self.digest()
        self.assertEqual(
            [entry["path"] for entry in baseline["changed_files"]],
            ["aaa.txt", "zzz.txt"],
        )
        self.assert_checks(baseline, ["c3", "c4", "c5"], 2)

        # Size each limit from the fixture so changes in digest prose are harmless.
        def just_below(reference):
            limit = len(encoded(reference).encode()) - 1
            with mock.patch.object(resumption_digest, "MAX_BYTES", limit):
                result = self.digest()
            self.assertLessEqual(len(encoded(result).encode()), limit)
            self.assertEqual(result["changed_files_total"], 2)
            return result

        # Mild pressure drops the last changed file and preserves every check.
        digest = just_below(baseline)
        self.assertEqual(
            [entry["path"] for entry in digest["changed_files"]], ["aaa.txt"]
        )
        self.assertEqual(digest["changed_files_omitted"], 1)
        self.assert_checks(digest, ["c3", "c4", "c5"], 2)

        # Even with both files gone, the oldest remaining check must now go.
        digest = just_below(no_files)
        self.assertEqual(digest["changed_files"], [])
        self.assertEqual(digest["changed_files_omitted"], 2)
        self.assert_checks(digest, ["c4", "c5"], 3)

    def test_unclipped_multibyte_and_quote_path_keeps_flag_false(self):
        entry = self.digest_with_path('quotes "and" é')
        self.assertEqual(entry["path"], 'quotes "and" é')
        self.assertIs(entry["path_clipped"], False)


class OutputSampleTests(unittest.TestCase):
    def test_oversized_data_and_link_never_imply_whole_tree_freshness(self):
        from pathlib import Path

        from harness_lab.tools.run_checks import MAX_FILES, recovery_snapshot

        names = ["same", "edited", "gone", "new", "missing", "link", "large", "fifo"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path in ["same", "edited", "gone", "link", "unrelated"]:
                (root / path).write_text("old")
            (root / "large").write_bytes(b"x" * (1024 * 1024 + 1))
            data = root / "input"
            data.mkdir()
            for i in range(MAX_FILES + 1):
                (data / str(i)).touch()
            start = recovery_snapshot(root, names)
            self.assertEqual(start["reason"], "File count limit")
            (root / "edited").write_text("upd")
            (root / "gone").unlink()
            (root / "new").write_text("data")
            (root / "link").unlink()
            (root / "link").symlink_to("same")
            (root / "unrelated").write_text("outside the projection")
            os.mkfifo(root / "fifo")
            current = recovery_snapshot(root, names)
            facts = resumption_digest.from_snapshots(start, current, History(), None)
            self.assertEqual(facts["file_comparison"], "unavailable")
            self.assertNotIn("changed_files_total", facts)
            self.assertEqual(
                facts["partial_outputs"],
                dict(same="same_bytes", edited="modified", gone="deleted", new="added",
                     missing="missing", link="unavailable", large="unavailable", fifo="unavailable"),
            )
            self.assertLessEqual(len(encoded(facts).encode()), MAX_BYTES)
            facts = resumption_digest.from_snapshots({"status": "unavailable"}, current, History(), None)
            self.assertNotIn("partial_outputs", facts)
            for paths in [["../outside"], ["dir/link"], ["/etc/passwd"], names * 2]:
                with self.assertRaises(ValueError):
                    recovery_snapshot(root, paths)

    def test_full_walk_at_start_and_unavailable_at_reset(self):
        from pathlib import Path

        from harness_lab.tools.run_checks import recovery_snapshot

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "report").write_text("same")
            start = recovery_snapshot(root, ["report"])
            self.assertEqual(start["status"], "captured")
            (root / "other").symlink_to("report")
            current = recovery_snapshot(root, ["report"])
            facts = resumption_digest.from_snapshots(start, current, History(), None)
            self.assertEqual(facts["comparison_unavailable"], {"current": "Nonregular snapshot entry"})
            self.assertEqual(facts["partial_outputs"], {"report": "same_bytes"})
            self.assertEqual(recovery_snapshot(root, []), snapshot(root, "."))


if __name__ == "__main__":
    unittest.main()
