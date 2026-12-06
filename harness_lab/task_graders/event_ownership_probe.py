"""Observe synchronous interruptions in one disposable Event v13 process."""

import builtins
import contextlib
import io
import json
import os
import sqlite3
import sys
from unittest.mock import patch


def closed(connection):
    try:
        sqlite3.Connection.in_transaction.__get__(connection)
    except sqlite3.ProgrammingError:
        return True
    return False


def observe(mode):
    interrupt = SystemExit("ownership probe")
    connections = []
    streams = []
    descriptors = []
    injections = []
    constructing = mode == "setup-commit"
    connect = sqlite3.connect
    path = os.path.abspath("probe/events.jsonl")
    identity = os.stat(path)

    def input_file(file):
        if not isinstance(file, int):
            return os.path.abspath(os.fsdecode(file)) == path
        try:
            return os.path.samestat(os.fstat(file), identity)
        except OSError:
            return False

    os_open, os_close = os.open, os.close

    def tracked_os_open(*args, **kwargs):
        fd = os_open(*args, **kwargs)
        if input_file(fd):
            descriptors.append(fd)
        return fd

    def tracked_os_close(fd):
        should_interrupt = mode == "file-close" and input_file(fd)
        os_close(fd)
        if should_interrupt:
            inject()

    def inject():
        injections.append(mode)
        raise interrupt

    def tracked_connect(*args, **kwargs):
        factory = (
            args[5] if len(args) > 5 else kwargs.get("factory", sqlite3.Connection)
        )

        class Connection(factory):
            def commit(self):
                if constructing:
                    inject()
                return super().commit()

            def close(self):
                super().close()
                if mode == "store-close":
                    inject()

        if len(args) > 5:
            args = (*args[:5], Connection, *args[6:])
        else:
            kwargs["factory"] = Connection
        db = connect(*args, **kwargs)
        connections.append(db)
        return db

    def track_open(opener):
        def opened(file, *args, **kwargs):
            stream = opener(file, *args, **kwargs)
            if input_file(file):
                streams.append(stream)
                if mode == "file-close":
                    real_close = stream.close

                    def interrupted_close():
                        real_close()
                        inject()

                    stream.close = interrupted_close
            return stream

        return opened

    with (
        patch.object(sqlite3, "connect", tracked_connect),
        patch.object(sqlite3.dbapi2, "connect", tracked_connect),
        patch.object(os, "open", tracked_os_open),
        patch.object(os, "close", tracked_os_close),
        patch.object(builtins, "open", track_open(builtins.open)),
        patch.object(io, "open", track_open(io.open)),
        contextlib.redirect_stdout(io.StringIO()),
        contextlib.redirect_stderr(io.StringIO()),
    ):
        from eventlog.store import EventStore

        returned = False
        original_error = False
        try:
            if mode == "setup-commit":
                store = EventStore("probe/events.db")
                returned = True
                constructing = False
                store.close()
            else:
                from eventlog.cli import main

                main(["probe/events.db", path])
        except BaseException as error:
            original_error = error is interrupt
        return {
            "injected": bool(injections),
            "constructor_returned": returned,
            "original_exception": original_error,
            "connections": len(connections),
            "all_connections_closed": all(closed(db) for db in connections),
            "files": len(streams) + len(descriptors),
            "all_files_closed": all(stream.closed for stream in streams)
            and not any(input_file(fd) for fd in descriptors),
        }


if __name__ == "__main__":
    sys.path.insert(0, os.getcwd())
    print(json.dumps(observe(sys.argv[1])))
