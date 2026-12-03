"""Tests for workspace snapshot export/import entry and byte limits."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
with mock.patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import sandbox
    import sandbox_worker


def _make_tree(root, files, dirs):
    root = Path(root)
    for rel in dirs:
        (root / rel).mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


class SnapshotLimitsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def _tree(self, files, dirs=()):
        return _make_tree(self.base / "tree", files, dirs)

    def _export(self, root):
        archive = self.base / "snapshot.tar"
        result = sandbox_worker.export_tree(root, archive)
        return archive, result

    def test_deployed_limits_agree(self):
        self.assertEqual(sandbox.MAX_FILES, sandbox_worker.MAX_FILES)
        self.assertEqual(sandbox.WORK_BYTES, sandbox_worker.WORK_BYTES)

    def test_export_entry_limit_equality(self):
        tree = self._tree({"a.txt": b"a", "b.txt": b"b"}, dirs=["empty"])
        with mock.patch.object(sandbox_worker, "MAX_FILES", 3):
            _, result = self._export(tree)
        self.assertEqual(result["entries"], 3)
        self.assertEqual(result["regular_files"], 2)

    def test_export_entry_limit_one_over(self):
        tree = self._tree(
            {"a.txt": b"a", "b.txt": b"b", "c.txt": b"c"}, dirs=["empty"]
        )
        with mock.patch.object(sandbox_worker, "MAX_FILES", 3):
            with self.assertRaisesRegex(ValueError, "limit exceeded"):
                self._export(tree)

    def test_export_byte_limit_equality(self):
        tree = self._tree({"a.txt": b"0123", "b.txt": b"456789"})
        with mock.patch.object(sandbox_worker, "WORK_BYTES", 10):
            _, result = self._export(tree)
        self.assertEqual(result["file_bytes"], 10)

    def test_export_byte_limit_one_over(self):
        tree = self._tree({"a.txt": b"0123", "b.txt": b"4567890"})
        with mock.patch.object(sandbox_worker, "WORK_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "limit exceeded"):
                self._export(tree)

    def test_import_entry_limit_equality(self):
        tree = self._tree({"a.txt": b"a", "b.txt": b"b"}, dirs=["empty"])
        archive, _ = self._export(tree)
        dest = self.base / "out"
        with mock.patch.object(sandbox, "MAX_FILES", 3):
            sandbox.unpack_snapshot(archive, dest)
        self.assertTrue((dest / "empty").is_dir())
        self.assertEqual((dest / "a.txt").read_bytes(), b"a")
        self.assertEqual((dest / "b.txt").read_bytes(), b"b")

    def test_import_entry_limit_one_over(self):
        tree = self._tree(
            {"a.txt": b"a", "b.txt": b"b", "c.txt": b"c"}, dirs=["empty"]
        )
        archive, _ = self._export(tree)
        dest = self.base / "out"
        with mock.patch.object(sandbox, "MAX_FILES", 3):
            with self.assertRaisesRegex(ValueError, "Unsafe snapshot entry"):
                sandbox.unpack_snapshot(archive, dest)
        self.assertFalse(dest.exists())

    def test_import_byte_limit_equality(self):
        tree = self._tree({"a.txt": b"0123", "b.txt": b"456789"})
        archive, _ = self._export(tree)
        dest = self.base / "out"
        with mock.patch.object(sandbox, "WORK_BYTES", 10):
            sandbox.unpack_snapshot(archive, dest)
        self.assertEqual((dest / "a.txt").read_bytes(), b"0123")
        self.assertEqual((dest / "b.txt").read_bytes(), b"456789")

    def test_import_byte_limit_one_over(self):
        tree = self._tree({"a.txt": b"0123", "b.txt": b"4567890"})
        archive, _ = self._export(tree)
        dest = self.base / "out"
        with mock.patch.object(sandbox, "WORK_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "Oversized workspace snapshot"):
                sandbox.unpack_snapshot(archive, dest)
        self.assertFalse(dest.exists())

    def test_round_trip_preserves_contents_and_empty_dirs(self):
        files = {
            "a.txt": b"alpha",
            "sub/b.txt": b"beta",
            "sub/deep/c.txt": b"gamma",
        }
        dirs = ["empty", "sub/empty2"]
        tree = self._tree(files, dirs)
        archive, _ = self._export(tree)
        dest = self.base / "out"
        sandbox.unpack_snapshot(archive, dest)
        for rel, content in files.items():
            self.assertEqual((dest / rel).read_bytes(), content)
        self.assertTrue((dest / "empty").is_dir())
        self.assertTrue((dest / "sub" / "empty2").is_dir())
        actual = {str(p.relative_to(dest)) for p in dest.rglob("*")}
        expected = {
            "a.txt",
            "sub",
            "sub/b.txt",
            "sub/deep",
            "sub/deep/c.txt",
            "empty",
            "sub/empty2",
        }
        self.assertEqual(actual, expected)


if __name__ == "__main__":
    unittest.main()
