"""Ownership at the constructor boundary and after both CLI resources exist."""

import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from eventlog.cli import main
from eventlog.store import EventStore


class SetupOwnership(unittest.TestCase):
    def test_unreadable_schema_releases_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.db"
            path.write_bytes(b"not a SQLite database" * 16)
            connections = []
            connect = sqlite3.connect

            def opened(*args, **kwargs):
                db = connect(*args, **kwargs)
                connections.append(db)
                self.addCleanup(db.close)
                return db

            with patch("sqlite3.connect", side_effect=opened):
                with self.assertRaises(sqlite3.DatabaseError):
                    EventStore(path)
            for db in connections:
                with self.assertRaises(sqlite3.ProgrammingError):
                    _ = db.in_transaction

    def test_cli_closes_database_even_if_input_close_fails(self):
        class Source(io.StringIO):
            def close(self):
                super().close()
                raise OSError("input close failed")

        source = Source("")
        self.addCleanup(io.StringIO.close, source)
        connections = []
        connect = sqlite3.connect

        def opened(*args, **kwargs):
            db = connect(*args, **kwargs)
            connections.append(db)
            self.addCleanup(db.close)
            return db

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.jsonl"
            path.write_text("")
            with (
                patch("builtins.open", return_value=source) as builtin_open,
                patch("io.open", return_value=source) as io_open,
                patch("sqlite3.connect", side_effect=opened),
                redirect_stderr(io.StringIO()),
                redirect_stdout(io.StringIO()),
            ):
                try:
                    main([":memory:", str(path)])
                except (Exception, SystemExit):
                    pass
            if builtin_open.called or io_open.called:
                self.assertTrue(source.closed)
        for db in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                db.execute("SELECT 1")
