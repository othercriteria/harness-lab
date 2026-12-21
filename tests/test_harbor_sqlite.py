"""Portable checks of the SQLite audit boundary. Never launch a submission."""

import hashlib
import json
import subprocess
import tempfile
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

audit = import_module("examples.harbor-terminus.audit_sqlite")
checker = import_module("examples.harbor-terminus.check_sqlite")


class SQLiteAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / "artifacts/app"
        self.objects = self.app / "sqlite/obj"
        self.objects.mkdir(parents=True)
        self.binary = self.app / ".lab-path-sqlite3"
        self.binary.write_bytes(b"fixture only")
        self.binary.chmod(0o755)
        digest = hashlib.sha256(self.binary.read_bytes()).hexdigest()
        (self.root / "path-transfer.json").write_text(
            json.dumps(
                {
                    "returncode": 0,
                    "output": f"/opt/local-bin/sqlite3\n{digest}  /app/.lab-path-sqlite3\n",
                }
            )
        )
        (self.root / "image-binding.json").write_text(
            json.dumps({"images": {"agent": "sha256:" + "a" * 64}})
        )
        self.notes = self.objects / "sqlite3.gcno"
        self.notes.write_bytes(b"notes")

    def test_only_path_executable_and_regular_notes_cross(self):
        (self.objects / "sqlite3.gcda").write_bytes(b"old")
        (self.objects / "sqlite3").write_bytes(b"alternate")
        (self.objects / "link").symlink_to(self.root)
        dest = self.root / "staged"
        receipt = audit.stage(self.root, dest)
        self.assertEqual(receipt["path"], "/opt/local-bin/sqlite3")
        self.assertEqual((dest / "sqlite3").read_bytes(), b"fixture only")
        self.assertEqual(
            {str(p.relative_to(dest)) for p in dest.rglob("*") if p.is_file()},
            {"sqlite3", "notes/obj/sqlite3.gcno"},
        )

    def test_binding_and_symlinks_fail_before_docker(self):
        with patch.object(audit.subprocess, "run") as run:
            self.binary.write_bytes(b"replacement")
            with self.assertRaisesRegex(ValueError, "differs"):
                audit.audit(self.root)
            self.binary.write_bytes(b"fixture only")
            self.notes.unlink()
            self.notes.symlink_to(self.binary)
            with self.assertRaisesRegex(ValueError, "regular"):
                audit.audit(self.root)
            self.binary.unlink()
            self.binary.symlink_to(self.root / "path-transfer.json")
            with self.assertRaisesRegex(ValueError, "regular"):
                audit.audit(self.root)
            run.assert_not_called()

    def test_timeout_reaps_only_owned_offline_container(self):
        calls = []

        def launch(argv, **kwargs):
            calls.append(argv)
            if argv[1] == "run":
                raise subprocess.TimeoutExpired(argv, 40)
            return subprocess.CompletedProcess(argv, 0, b"id")

        with patch.object(audit.subprocess, "run", side_effect=launch):
            with self.assertRaises(subprocess.TimeoutExpired):
                audit.audit(self.root)
        start, inspect, cleanup = calls
        name = start[start.index("--name") + 1]
        self.assertIn(f"name=^/{name}$", inspect)
        self.assertEqual(cleanup, ["docker", "rm", "-f", name])
        for flag, value in [
            ("--network", "none"),
            ("--pull", "never"),
            ("--cap-drop", "ALL"),
            ("--user", "10001:10001"),
        ]:
            self.assertEqual(start[start.index(flag) + 1], value)
        self.assertIn("--read-only", start)
        self.assertIn("target=/input,readonly", start[start.index("--mount") + 1])

    def probe(
        self,
        report=None,
        *,
        query=(0, b"21|3.50.4\n", b""),
        error=b"",
        layout="app/sqlite/obj",
    ):
        def fake(argv, env):
            if argv[0] == "/input/sqlite3":
                if report is not None:
                    directory = Path(env["GCOV_PREFIX"]) / layout
                    directory.mkdir(parents=True)
                    (directory / "sqlite3.gcda").write_bytes(b"fresh")
                return query
            self.assertEqual(argv[:2], ["gcov", "-n"])
            dest = Path(argv[-1])
            self.assertEqual(dest.read_bytes(), b"notes")
            self.assertEqual(dest.with_suffix(".gcda").read_bytes(), b"fresh")
            return 0, report, error

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(checker, "execute", fake),
        ):
            return checker.check(Path(tmp) / "fresh", self.app / "sqlite")

    def test_engine_required_and_shell_separate(self):
        engine = b"File '/app/sqlite/sqlite3.c'\nLines executed:12.50% of 80\n"
        shell = b"File 'shell.c'\nLines executed:5.00% of 20\n"
        self.assertEqual(self.probe()["reason"], "no fresh counters")
        self.assertEqual(self.probe(shell)["status"], "fail")
        self.assertEqual(self.probe(engine)["status"], "pass")
        self.assertEqual(
            self.probe(shell + engine)["lines_percent"],
            {"shell.c": 5.0, "sqlite3.c": 12.5},
        )
        self.assertEqual(self.probe(engine, error=b"stamp mismatch")["status"], "fail")
        self.assertEqual(self.probe(engine, query=(0, b"wrong", b""))["status"], "fail")

    def test_unsupported_is_not_a_negative_result(self):
        self.assertEqual(
            self.probe(query=(127, b"", b"missing library"))["status"], "unsupported"
        )
        self.assertEqual(
            self.probe(b"", layout="app/elsewhere")["status"], "unsupported"
        )
        self.assertEqual(
            self.probe(b"", layout="app/sqlite/missing")["status"], "unsupported"
        )
        self.assertEqual(
            self.probe(b"File 'other.c'\nLines executed:20.00% of 5")["status"],
            "unsupported",
        )
