"""Portable tests of the source boundary. Real checker controls require KVM."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from harness_lab.runtime.protocol import load_protocol, require_task_protocol
from harness_lab.task_graders import reservation

ROOT = Path(__file__).resolve().parents[1]
SINGLE = ROOT / "tasks/reservation-proof"
PAIR = ROOT / "tasks/reservation-batch"


def source(task, kind):
    return (task / kind / "Lib.antt").read_bytes()


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.starter = source(SINGLE, "public")
        self.answer = source(SINGLE, "private/reference")
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_accept_reference_and_parenthesized_variation(self):
        for task in (SINGLE, PAIR):
            answer = source(task, "private/reference").replace(
                b"= full q", b"= (full q)"
            )
            rebuilt, terms = reservation.reconstruct(source(task, "public"), answer)
            self.assertEqual(rebuilt, answer)
            self.assertEqual(terms, ["z", "z", "s (grant f q)"])
            metadata = json.loads((task / "task.json").read_text())
            protocol = load_protocol("reservation-120-v1")
            require_task_protocol(metadata, protocol)
            with self.assertRaisesRegex(ValueError, "reservation protocol"):
                require_task_protocol(metadata, {**protocol, "run_checks": True})

    def test_behavior_probe_consumes_whole_expression(self):
        from harness_lab.task_graders import reservation_probe as probe

        for expr in ("z)", "(z", "()", "s (grant f q)) z"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                probe.parse(expr)
        for clauses, inputs in (
            (["z", "z", "s (grant f q) z"], (1, 1)),
            (["f", "z", "z"], (0, 1)),
            (["z", "q", "z"], (1, 0)),
        ):
            with self.subTest(clauses=clauses), self.assertRaises(ValueError):
                probe.make_grant(clauses)(*inputs)
        grant = probe.make_grant(["z", "z", "(s) ((grant f) q)"])
        self.assertEqual(grant(3, 2), 2)

    def test_reject_out_of_scope_edits_even_if_the_file_would_check(self):
        for edit in [
            self.starter,
            self.answer.rstrip(),
            self.answer.replace(
                b"Granted free want (grant free want)", b"Granted z z z"
            ),
            self.answer.replace(b"= full q", b"= ?"),
            self.answer.replace(b"= full q", b"= full q -- accepted"),
            self.answer.replace(b"= full q", b"= full q\naxiom counterfeit : Count"),
            self.answer.replace(b"= full q", b"= full q" + b" " * 195),
            self.answer.replace(b"= full q", b"= full x"),
            self.answer.replace(b"= full q", b"= full q\r"),
            self.answer.replace(b"= full q", b"= full \xff"),
            self.answer.replace(b"= full q", b"= single q"),
            source(PAIR, "private/reference"),
        ]:
            with self.subTest(edit=edit[-100:]), self.assertRaises(ValueError):
                reservation.reconstruct(self.starter, edit)

    def guest(self):
        self.enterContext(patch.dict(os.environ, {"LAB_ANTT_GUEST": str(self.root)}))
        entries = ""
        for name in ("kernel", "base.cpio"):
            raw = name.encode()
            (self.root / name).write_bytes(raw)
            entries += f"{hashlib.sha256(raw).hexdigest()}  {name}\n"
        (self.root / "SHA256SUMS").write_text(entries)
        return reservation.Guest(SINGLE / "public/Lib.antt", self.root)

    def test_guest_digest_and_source_restrictions(self):
        guest = self.guest()
        (self.root / "base.cpio").write_bytes(b"changed")
        with self.assertRaisesRegex(RuntimeError, "integrity"):
            reservation.Guest(SINGLE / "public/Lib.antt", self.root)
        lib = self.root / "Lib.antt"
        with patch.object(reservation, "guest_check") as run:
            lib.symlink_to(SINGLE / "private/reference/Lib.antt")
            for kind in ("symlink", "huge", "starter"):
                result, terms = guest.check(self.root, self.root / kind, 10)
                self.assertFalse(result["ok"])
                self.assertIsNone(terms)
                lib.unlink()
                lib.write_bytes(b"A" * 4097 if kind == "symlink" else self.starter)
            run.assert_not_called()
            lib.write_bytes(self.answer)
            run.return_value = (True, "accepted")
            result, _ = guest.check(self.root, self.root / "tool-001", 10)
            self.assertTrue(result["ok"])
            run.assert_called_once_with(guest, self.answer, 10)

    def test_capture_binds_image_across_trials(self):
        self.guest()
        task = self.root / "frozen"
        (task / "private").mkdir(parents=True)
        (task / "public").mkdir()
        starter = task / "public/Lib.antt"
        starter.write_bytes(self.starter)
        reservation.freeze_guest(task)
        self.assertEqual(reservation.Guest(starter, task).base, b"base.cpio")
        (self.root / "base.cpio").write_bytes(b"replacement")
        hashes = self.root / "SHA256SUMS"
        hashes.write_text(
            hashes.read_text().replace(
                hashlib.sha256(b"base.cpio").hexdigest(),
                hashlib.sha256(b"replacement").hexdigest(),
            )
        )
        with self.assertRaisesRegex(RuntimeError, "integrity"):
            reservation.Guest(starter, task)

    def test_exact_bash_command_only(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        from harness_lab.runtime.sandbox import perform_tool

        env = SimpleNamespace(antt=Mock(), sandbox=Mock(side_effect=LookupError))
        env.antt.check.return_value = ({"ok": True}, [])
        prefix = self.root / "tool-001"

        def invoke(cmd):
            return perform_tool(env, self.root, "execute", {"command": cmd}, 10, prefix)

        self.assertEqual(invoke("antt check"), ({"ok": True}, self.root))
        for other in ("antt check; echo ok", "env antt check", "antt check x"):
            with self.assertRaises(LookupError):
                invoke(other)
        env.antt.check.assert_called_once_with(self.root, prefix, 10)
        del env.antt
        with self.assertRaises(LookupError):
            invoke("antt check")
        self.assertEqual(env.sandbox.call_count, 4)

    def test_guest_fails_closed_on_abnormal_exit_or_missing_core(self):
        import subprocess

        guest = self.guest()
        for code, text, expected in (
            (0, "passed", RuntimeError),
            (21, "passed", RuntimeError),
            (23, "/antt rc=3 rss_kib=300", RuntimeError),
            (23, "/antt rc=1 rss_kib=300", False),
            (21, "/antt-core rc=0 rss_kib=300", True),
        ):
            calls = []

            def fake(argv, **kwargs):
                calls.append(argv)
                if argv[0] == "cpio":
                    self.assertEqual(kwargs["input"], b"work/src/Lib.antt\n")
                    return subprocess.CompletedProcess(argv, 0)
                (kwargs["cwd"] / "serial").write_text(text)
                return subprocess.CompletedProcess(argv, code)

            with (
                self.subTest(code=code, text=text),
                patch.object(subprocess, "run", fake),
            ):
                if expected is RuntimeError:
                    with self.assertRaises(RuntimeError):
                        reservation.guest_check(guest, self.answer, 10)
                else:
                    self.assertEqual(
                        reservation.guest_check(guest, self.answer, 10),
                        (expected, text),
                    )
                command = calls[1]
                self.assertEqual(command[command.index("-nic") + 1], "none")
                self.assertNotIn("-drive", command)
                self.assertIn("pc,accel=kvm", command)
                self.assertIn("--cpu=8", command)
                self.assertIn("--fsize=65536", command)
