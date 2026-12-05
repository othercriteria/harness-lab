"""Isolated observation driver for the SQLite ledger case probe.

Runs the submitted migrator's plan() once against each of two in-memory
SQLite databases whose ledger tables differ only in physical identifier
spelling (lowercase vs uppercase). Prints one JSON object keyed by those
spellings with the actual planner return values. Planner failures propagate
as execution failures.
"""

import hashlib
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.getcwd())

from migrator.discovery import Migration
from migrator.planner import plan

SQL = "CREATE TABLE probe_ledger_example (id INTEGER PRIMARY KEY);"
NAME = "0001_init.sql"
VERSION = 1

CHECKSUM = hashlib.sha256(SQL.encode("utf-8")).hexdigest()
MIGRATION = Migration(VERSION, NAME, SQL, CHECKSUM)

LEDGER_SCHEMA = (
    "CREATE TABLE {name} (version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL)"
)


def observe(spelling):
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute(LEDGER_SCHEMA.format(name=spelling))
        connection.execute(
            f"INSERT INTO {spelling} (version, name, checksum) VALUES (?, ?, ?)",
            (VERSION, NAME, CHECKSUM),
        )
        connection.commit()
        return plan(connection, [MIGRATION])
    finally:
        connection.close()


def main():
    results = {}
    for spelling in ("schema_migrations", "SCHEMA_MIGRATIONS"):
        results[spelling] = observe(spelling)
    print(json.dumps(results))


if __name__ == "__main__":
    main()
