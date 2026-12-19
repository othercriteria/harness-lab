"""Exercise the developer runner as a command, using tiny throwaway suites."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestRunnerTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.tests = self.root / "tests"
        self.tests.mkdir()
        (self.tests / "__init__.py").touch()
        shutil.copyfile(ROOT / "tests/run.py", self.tests / "run.py")
        (self.tests / "portable.py").write_text(
            "def load_tests(loader, tests, pattern):\n"
            "    return loader.loadTestsFromNames(['tests.test_first', 'tests.test_second'])\n"
        )
        (self.tests / "test_first.py").write_text(
            """import unittest
from pathlib import Path

def setUpModule():
    Path('setup').touch(exist_ok=False)

def tearDownModule():
    Path('teardown').touch(exist_ok=False)

class One(unittest.TestCase):
    def test_first(self):
        Path('first').touch(exist_ok=False)

class Two(unittest.TestCase):
    def test_second(self):
        self.assertTrue(Path('first').exists())
        self.skipTest('test skip')
"""
        )
        self.second = self.tests / "test_second.py"
        self.second.write_text(
            "import unittest\nclass Other(unittest.TestCase):\n"
            "    def test_other(self): pass\n"
        )
        (self.tests / "test_full_only.py").write_text(
            "import unittest\nclass Extra(unittest.TestCase):\n"
            "    def test_extra(self): self.fail('full discovery sentinel')\n"
        )

    def invoke(self, *options, live=False):
        env = dict(
            os.environ, PYTHONPATH=str(ROOT), LAB_TEST_HOST_GUARD="1" if live else "0"
        )
        env.pop("MEMORY_SCOPE_LIVE_ROOT", None)
        return subprocess.run(
            [sys.executable, "-BS", "-m", "tests.run", "-j", "2", *options],
            cwd=self.root,
            env=env,
            text=True,
            capture_output=True,
            timeout=20,
        )

    def test_portable_counts_skips_and_preserves_module_fixtures(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 3 tests", result.stderr)
        self.assertIn("2 processes, 1 skipped", result.stderr)
        self.assertTrue((self.root / "teardown").exists())

    def test_discovery_preserves_failure_trace_and_exit_status(self):
        result = self.invoke("--full")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Ran 4 tests", result.stderr)
        self.assertIn("FAIL: test_extra", result.stderr)
        self.assertIn("AssertionError: full discovery sentinel", result.stderr)

    def test_live_host_opt_in_forces_serial_execution(self):
        result = self.invoke("--full", live=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("serial execution", result.stderr)
        self.assertIn("AssertionError: full discovery sentinel", result.stderr)
        self.assertNotIn("processes", result.stderr)

    def test_serial_selection_and_invalid_process_count(self):
        self.assertEqual(self.invoke("--jobs", "0").returncode, 2)
        result = self.invoke("-j", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Ran 3 tests", result.stderr)
        self.assertNotIn("processes", result.stderr)

    def test_broken_import_cannot_be_lost(self):
        self.second.write_text("raise ImportError('import sentinel')\n")
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImportError: import sentinel", result.stderr)

    def test_lost_process_is_a_failure_even_with_zero_exit_code(self):
        self.second.write_text(
            "import os, unittest\nclass Other(unittest.TestCase):\n"
            "    def test_other(self): os._exit(0)\n"
        )
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("BrokenProcessPool", result.stderr)
        self.assertIn("repeat with -j 1", result.stderr)
