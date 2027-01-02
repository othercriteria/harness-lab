"""Worker edit and write contracts, exercised on disposable workspace files."""

import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.call_budget import MAX_CALLS
from harness_lab.runtime import sandbox
from harness_lab.runtime import sandbox_worker as worker
from harness_lab.tools import edit_file, write_file


class RejectedDraftTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.args = {"path": "/tmp/user-chosen", "content": "café\r\n\0$(exit 2)"}
        self.error = {"code": "PATH_NOT_ALLOWED"}
        self.native = {"returncode": 1, "stdout": json.dumps({"error": self.error})}
        self.harbor = {"returncode": 1, "stderr": json.dumps(self.error)}

    def test_only_refused_scratch_writes_create_a_reference(self):
        for path, result in (
            ("notes", self.native),
            ("/outside", self.harbor),
            ("/tmp/notes", {**self.harbor, "returncode": 0}),
            ("/tmp/notes", {"returncode": 1, "stderr": "PATH_NOT_ALLOWED"}),
            ("/tmp/notes", {"returncode": 1, "stdout": '{"code":"IO_ERROR"}'}),
        ):
            self.assertIsNone(write_file.rejected_draft(
                self.root, 1, dict(self.args, path=path), result
            ))
        self.assertEqual(list(self.root.iterdir()), [])
        for number, result in ((1, self.native), (MAX_CALLS, self.harbor)):
            draft = write_file.rejected_draft(self.root, number, self.args, result)
            self.assertEqual(draft.path, f"/drafts/d{number:04d}")
            self.assertIn(draft.path, draft.notice())
            self.assertNotIn(self.args["content"], draft.notice())
            self.assertEqual(draft.validated_bytes(self.root), self.args["content"].encode())
            with self.assertRaises(FileExistsError):
                write_file.rejected_draft(self.root, number, self.args, result)

    def test_invalid_number_or_oversize_cannot_stage_a_file(self):
        with self.assertRaises(ValueError):
            write_file.rejected_draft(self.root, MAX_CALLS + 1, self.args, self.native)
        with self.assertRaises(worker.EditError):
            write_file.rejected_draft(
                self.root, 1, dict(self.args, content="é" * 16385), self.native
            )
        self.assertEqual(list(self.root.iterdir()), [])

    def test_reject_another_attempt_tamper_symlink_and_hardlink(self):
        draft = write_file.rejected_draft(self.root, 4, self.args, self.native)
        with self.assertRaisesRegex(ValueError, "identity"):
            draft.validated_bytes(self.root / "other")
        actual = draft.source.read_bytes()
        draft.source.write_bytes(b"x" * len(actual))
        with self.assertRaisesRegex(ValueError, "content"):
            draft.validated_bytes(self.root)
        other = self.root / "other"
        other.write_bytes(actual)
        for link in (draft.source.symlink_to, draft.source.hardlink_to):
            draft.source.unlink()
            link(other)
            with self.assertRaisesRegex(ValueError, "file"):
                draft.validated_bytes(self.root)

    def test_no_evaluation_or_file_tool_mount(self):
        draft = write_file.rejected_draft(self.root, 4, self.args, self.native)
        runtime = object.__new__(sandbox.Runtime)
        for mode, name, evaluation in (
            ("evaluate", "execute", None),
            ("tool", "execute", (self.root, "/evaluation")),
            ("tool", "write_file", None),
        ):
            with self.assertRaisesRegex(ValueError, "only available"):
                runtime.sandbox(
                    self.root, dict(mode=mode, name=name), self.root / "tool-005",
                    drafts=[draft], evaluation=evaluation,
                )


class FileMutationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.enterContext(patch.object(worker, "WORKSPACE", self.root))
        self.file = self.root / "notes"

    def write(self, content, path="notes"):
        args = {"path": path, "content": content}
        call = {"id": "w", "function": {"arguments": json.dumps(args)}}
        return worker.write_file(write_file.action(call)["arguments"])

    def edit(self, old, new, path="notes"):
        args = {"path": path, "old_text": old, "new_text": new}
        call = {"id": "e", "function": {"arguments": json.dumps(args)}}
        return worker.edit_file(edit_file.action(call)["arguments"])

    def test_literal_template_text_is_never_normalized_for_an_edit(self):
        self.write("sample = '<|start|>'\nsample = '< |start|>'\n")
        self.edit("sample = '< |start|>'", "label = '< |start|>'")
        self.assertEqual(
            self.file.read_bytes(), b"sample = '<|start|>'\nlabel = '< |start|>'\n"
        )
        with self.assertRaises(worker.EditError):
            self.edit("sample = '< |start|>'", "incorrect")

    def test_create_empty_then_rewrite_and_edit_exact_bytes(self):
        self.assertEqual(
            self.write(""),
            {
                "ok": True,
                "changed": True,
                "created": True,
                "path": "notes",
                "before_bytes": 0,
                "after_bytes": 0,
            },
        )
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o644)
        self.file.chmod(0o751)
        source = "\ufeffcafé\r\nend"
        result = self.write(source, str(self.file))
        self.assertFalse(result["created"])
        self.assertEqual(result["after_bytes"], len(source.encode()))
        self.assertEqual(self.file.read_bytes(), source.encode())
        result = self.edit("fé", "", "./notes")
        self.assertEqual(
            result,
            {
                "ok": True,
                "changed": True,
                "path": "notes",
                "matches": 1,
                "before_bytes": len(source.encode()),
                "after_bytes": len("\ufeffca\r\nend".encode()),
            },
        )
        self.assertEqual(self.file.read_bytes(), "\ufeffca\r\nend".encode())
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o751)

    def test_no_op_preserves_file_identity(self):
        self.file.write_bytes(b"old")
        before = self.file.stat()
        for result in (self.edit("old", "old"), self.write("old")):
            self.assertFalse(result["changed"])
        after = self.file.stat()
        self.assertEqual(
            (after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns)
        )

    def test_nonunique_and_missing_matches_leave_bytes_alone(self):
        self.file.write_bytes(b"aaa")
        for old, count in [("aa", 2), ("b", 0)]:
            with self.subTest(old=old), self.assertRaises(worker.EditError) as caught:
                self.edit(old, "x")
            self.assertEqual(caught.exception.details["code"], "MATCH_COUNT")
            self.assertEqual(caught.exception.details["actual"], count)
            self.assertEqual(self.file.read_bytes(), b"aaa")

    def test_directory_spelling_never_targets_a_regular_file(self):
        for path in (
            "notes/",
            "notes/.",
            "missing/../notes",
            "notes/../notes",
            # Even if the normalized destination is inside, the walk must stay inside.
            f"../{self.root.name}/notes",
        ):
            for tool, args in ((self.write, ("new",)), (self.edit, ("old", "new"))):
                with self.subTest(path=path, tool=tool.__name__):
                    self.file.write_bytes(b"old")
                    with self.assertRaises(worker.EditError):
                        tool(*args, path=path)
                    self.assertEqual(self.file.read_bytes(), b"old")
        with self.assertRaises(worker.EditError):
            self.write("new", "new-directory/")
        self.assertFalse((self.root / "new-directory").exists())

    def test_absolute_path_outside_workspace_rejected_with_retry_guidance(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        outside = Path(scratch.name) / "notes"
        for tool, args in ((self.write, ("new",)), (self.edit, ("old", "new"))):
            with (
                self.subTest(tool=tool.__name__),
                self.assertRaises(worker.EditError) as caught,
            ):
                tool(*args, path=str(outside))
            self.assertEqual(caught.exception.details["code"], "PATH_NOT_ALLOWED")
            self.assertIn(
                "workspace-relative path", caught.exception.details["message"]
            )
            self.assertIn("Bash", caught.exception.details["message"])
            self.assertIn("discarded after each call", caught.exception.details["message"])
        self.assertFalse(outside.exists())
        self.assertFalse(self.file.exists())
        self.assertTrue(self.write("old")["ok"])
        self.assertTrue(self.edit("old", "new")["ok"])
        self.assertEqual(self.file.read_bytes(), b"new")

    def test_large_draft_can_be_retried_inside_workspace(self):
        description = write_file.TOOL["function"]["parameters"]["properties"]["path"][
            "description"
        ]
        self.assertIn("/tmp", description)
        self.assertIn("Bash", description)
        self.assertIn("/workspace", description)
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / "draft.txt"
        content = "café draft line\r\n" * 800
        with self.assertRaises(worker.EditError) as caught:
            self.write(content, str(outside))
        self.assertEqual(caught.exception.details["code"], "PATH_NOT_ALLOWED")
        self.assertFalse(outside.exists())
        self.assertFalse((self.root / "draft.txt").exists())
        self.assertTrue(self.write(content, "draft.txt")["created"])
        self.assertEqual((self.root / "draft.txt").read_bytes(), content.encode())

    def test_persistent_scratch_changes_guidance_without_granting_write_access(self):
        outside = Path(self.enterContext(tempfile.TemporaryDirectory())) / "notes"
        for mutate, fields in (
            (worker.write_file, {"content": "new"}),
            (worker.edit_file, {"old_text": "old", "new_text": "new"}),
        ):
            with self.subTest(mutate=mutate), self.assertRaises(worker.EditError) as caught:
                mutate({"path": str(outside), **fields}, persistent_scratch=True)
            self.assertEqual(caught.exception.details["code"], "PATH_NOT_ALLOWED")
            self.assertIn("/tmp persist across calls", caught.exception.details["message"])
        self.assertFalse(outside.exists())

    def test_existing_parent_can_be_traversed_in_either_spelling(self):
        (self.root / "sub").mkdir()
        self.write("old", "sub/../notes")
        self.edit("old", "new", str(self.root / "sub" / ".." / "notes"))
        self.assertEqual(self.file.read_bytes(), b"new")

    def test_target_and_input_byte_limits(self):
        text = "é" * (worker.WRITE_TEXT_BYTES // 2)
        self.assertEqual(self.write(text)["after_bytes"], worker.WRITE_TEXT_BYTES)
        for operation, code in [
            (lambda: self.write(text + "a"), "WRITE_TOO_LARGE"),
            (lambda: self.edit("é", text), "EDIT_TOO_LARGE"),
            (lambda: self.edit("", "new"), "EMPTY_OLD_TEXT"),
        ]:
            with self.assertRaises(worker.EditError) as caught:
                operation()
            self.assertEqual(caught.exception.details["code"], code)
        self.assertEqual(self.file.read_bytes(), text.encode())
        full = b"x" + b"a" * (worker.EDIT_FILE_BYTES - 1)
        self.file.write_bytes(full)
        with self.assertRaises(worker.EditError) as caught:
            self.edit("x", "xx")
        self.assertEqual(caught.exception.details["code"], "FILE_TOO_LARGE")
        self.assertEqual(self.file.read_bytes(), full)
        self.assertTrue(self.edit("x", "y")["changed"])

    def test_uneditable_file_is_preserved(self):
        for data, code in [
            (b"\xff", "NOT_UTF8"),
            (b"x" * (worker.EDIT_FILE_BYTES + 1), "FILE_TOO_LARGE"),
        ]:
            self.file.write_bytes(data)
            for operation in (lambda: self.edit("x", "y"), lambda: self.write("new")):
                with self.assertRaises(worker.EditError) as caught:
                    operation()
                self.assertEqual(caught.exception.details["code"], code)
                self.assertEqual(self.file.read_bytes(), data)

    def test_edit_never_creates_a_target_or_parent(self):
        with self.assertRaises(worker.EditError) as caught:
            self.edit("old", "new")
        self.assertEqual(caught.exception.details["code"], "IO_ERROR")
        with self.assertRaises(worker.EditError) as caught:
            self.edit("old", "new", "missing/notes")
        self.assertEqual(caught.exception.details["code"], "PARENT_NOT_FOUND")
        self.assertEqual(list(self.root.iterdir()), [])

    def test_write_creates_nested_parents_only_for_a_direct_destination(self):
        path = self.root / "new" / "nested" / "notes"
        first = self.write("café", str(path))
        self.assertTrue(first["created"])
        self.assertEqual(first["path"], "new/nested/notes")
        self.assertEqual(path.read_bytes(), "café".encode())
        self.assertFalse(self.write("café", "./new/nested/notes")["changed"])
        self.assertFalse(self.write("", "new/nested/notes")["created"])
        self.assertEqual(path.read_bytes(), b"")
        with self.assertRaises(worker.EditError):
            self.write("new", "absent/deeper/../notes")
        self.assertFalse((self.root / "absent").exists())

    def test_parent_collisions_are_not_followed_or_replaced(self):
        self.file.write_bytes(b"old")
        (self.root / "link").symlink_to(self.root)
        (self.root / "broken").symlink_to(self.root / "absent")
        for parent in ("notes", "link", "broken"):
            with self.subTest(parent=parent), self.assertRaises(worker.EditError) as ex:
                self.write("new", f"{parent}/sub/file")
            self.assertEqual(ex.exception.details["code"], "PATH_NOT_ALLOWED")
        self.assertEqual(self.file.read_bytes(), b"old")
        self.assertFalse((self.root / "sub").exists())
        self.assertFalse((self.root / "absent").exists())

    def test_failed_nested_write_rolls_back_only_new_directories(self):
        existing = self.root / "existing"
        existing.mkdir()
        with patch.object(worker.os, "replace", side_effect=OSError("replace failed")):
            with self.assertRaises(worker.EditError):
                self.write("new", "existing/one/two/file")
        self.assertEqual(list(existing.iterdir()), [])
        with self.assertRaises(worker.EditError):
            self.write("new", "existing/one/" + "x" * 256 + "/file")
        self.assertEqual(list(existing.iterdir()), [])

    def test_file_links_and_directories_are_never_replaced(self):
        self.file.write_bytes(b"old")
        (self.root / "link").symlink_to(self.file)
        (self.root / "dir").mkdir()
        for name in ("link", "dir"):
            for tool, args in ((self.write, ("new",)), (self.edit, ("old", "new"))):
                with (
                    self.subTest(name=name, tool=tool.__name__),
                    self.assertRaises(worker.EditError),
                ):
                    tool(*args, path=name)
        self.assertTrue((self.root / "dir").is_dir())
        self.assertTrue((self.root / "link").is_symlink())
        self.assertEqual(self.file.read_bytes(), b"old")

    def test_invalid_arguments_fail_at_admission(self):
        for module, fields in (
            (write_file, {"content": "x"}),
            (edit_file, {"old_text": "x", "new_text": ""}),
        ):
            for args, code in [
                ({"path": "notes", **fields, "extra": ""}, "ARGUMENTS"),
                ({"path": 7, **fields}, "ARGUMENTS"),
                ({"path": "é" * 513, **fields}, "PATH_NOT_ALLOWED"),
                ({"path": "a\x00b", **fields}, "PATH_NOT_ALLOWED"),
                ({"path": "\udfff", **fields}, "NOT_UTF8"),
            ]:
                with (
                    self.subTest(tool=module.NAME, code=code),
                    self.assertRaises(worker.EditError) as caught,
                ):
                    module.parse(json.dumps(args))
                self.assertEqual(caught.exception.details["code"], code)
            for raw in ('{"path":"first","path":"second"}', " " * 262145):
                with self.subTest(tool=module.NAME), self.assertRaises(ValueError):
                    module.parse(raw)

    def test_failed_replace_preserves_destination_and_removes_temporary(self):
        self.file.write_bytes(b"old")
        for operation in (lambda: self.edit("old", "new"), lambda: self.write("new")):
            with patch.object(
                worker.os, "replace", side_effect=OSError("replace failed")
            ):
                with self.assertRaises(worker.EditError) as caught:
                    operation()
            self.assertEqual(caught.exception.details["code"], "IO_ERROR")
            self.assertEqual(self.file.read_bytes(), b"old")
            self.assertEqual(list(self.root.iterdir()), [self.file])
