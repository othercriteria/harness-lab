"""Exercise the operator's real mount view on ordinary and linked worktrees."""

import errno
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "scripts/with-readonly-receiver"


@unittest.skipUnless(shutil.which("bwrap"), "Bubblewrap is required for mount tests")
class ReadOnlyReceiverTests(unittest.TestCase):
    def test_worktree_and_git_metadata_are_read_only(self):
        control = subprocess.run(
            ["bwrap", "--ro-bind", "/", "/", "--", "true"],
            capture_output=True,
            text=True,
        )
        if control.returncode and any(
            reason in control.stderr.lower()
            for reason in (
                "operation not permitted",
                "permission denied",
                "no permissions to create",
            )
        ):
            self.skipTest("host policy prevents creating a Bubblewrap namespace")
        self.assertEqual(control.returncode, 0, control.stderr)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            main, linked = root / "main", root / "linked"
            subprocess.run(["git", "init", "-q", main], check=True)
            (main / "text").write_text("original")

            def git(*args):
                subprocess.run(["git", "-C", main, *args], check=True)

            git("add", "text")
            git(
                "-c",
                "user.name=Control",
                "-c",
                "user.email=control@localhost",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "base",
            )
            git("worktree", "add", "-q", "--detach", linked)
            for repo in (main, linked):
                with self.subTest(repo=repo):
                    result = subprocess.run(
                        [WRAPPER, repo, sys.executable, "-IBS", __file__, repo],
                        cwd=repo,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual((repo / "text").read_text(), "original")
                    self.assertEqual((root / "stage").read_text(), "writable")


if __name__ == "__main__":
    repo = Path(sys.argv[1])
    paths = [Path("text")]
    for opt in ("--absolute-git-dir", "--git-common-dir"):
        directory = subprocess.check_output(
            ["git", "rev-parse", "--path-format=absolute", opt], text=True
        ).strip()
        paths.append(Path(directory) / "mount-probe")
    for path in paths:
        try:
            path.write_text("unexpected write")
        except OSError as error:
            if error.errno != errno.EROFS:
                raise
        else:
            sys.exit(f"Expected a read-only mount at {path}")
    (repo.parent / "stage").write_text("writable")
