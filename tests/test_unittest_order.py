"""Catch tests omitted by a script entry point or the portable selection."""

import ast
import unittest
from pathlib import Path

from tests.portable import CASES

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _is_guard(node):
    if not isinstance(node, ast.If) or node.orelse or len(node.body) != 1:
        return False
    match node.test:
        case ast.Compare(
            ast.Name("__name__"), [ast.Eq()], [ast.Constant("__main__")]
        ) | ast.Compare(ast.Constant("__main__"), [ast.Eq()], [ast.Name("__name__")]):
            pass
        case _:
            return False
    match node.body[0]:
        case ast.Expr(ast.Call(ast.Attribute(ast.Name("unittest"), "main"), [], [])):
            return True
    return False


def _is_test_case_base(node):
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "TestCase"
        and isinstance(node.value, ast.Name)
        and node.value.id == "unittest"
    )


def late_tests(source):
    """Match the repo's literal spellings only. Never run the file being checked."""
    body = ast.parse(source).body
    if any(isinstance(n, _FUNCTIONS) and n.name == "load_tests" for n in body):
        return []
    offenders = []
    seen_guard = False
    for node in body:
        if _is_guard(node):
            seen_guard = True
        if not seen_guard or not isinstance(node, ast.ClassDef):
            continue
        if not any(_is_test_case_base(b) for b in node.bases):
            continue
        if any(
            isinstance(m, _FUNCTIONS) and m.name.startswith("test") for m in node.body
        ):
            offenders.append(node.lineno)
    return offenders


GUARD = 'if __name__ == "__main__":\n    unittest.main()\n'
CASE = "class A(unittest.TestCase):\n    def test_x(self): pass\n"


class LateTestsTest(unittest.TestCase):
    def test_class_after_guard_flagged(self):
        late = CASE.replace("class A", "class B")
        self.assertEqual(late_tests(CASE + GUARD + late), [5])
        self.assertEqual(late_tests(GUARD + CASE + late), [3, 5])
        self.assertEqual(late_tests(CASE + GUARD), [])
        self.assertEqual(late_tests(CASE), [])

    def test_reversed_equality_and_async_method(self):
        guard = 'if "__main__" == __name__:\n    unittest.main()\n'
        self.assertEqual(late_tests(guard + CASE.replace("def ", "async def ")), [3])

    def test_guard_variants_not_matched(self):
        for guard in (
            GUARD + "    pass\n",
            GUARD + "else: pass\n",
            GUARD.replace("main()", "main(exit=False)"),
            GUARD.replace("==", "!="),
            GUARD.replace("unittest.main", "other.main"),
            repr(GUARD) + "\n",
        ):
            with self.subTest(guard=guard):
                self.assertEqual(late_tests(guard + CASE), [])

    def test_load_tests_ignored(self):
        hook = "def load_tests(loader, tests, pattern): return tests\n"
        self.assertEqual(late_tests(GUARD + CASE + hook), [])
        self.assertEqual(late_tests(GUARD + CASE + "async " + hook), [])

    def test_helpers_and_unrelated_bases(self):
        self.assertEqual(late_tests(GUARD + CASE.replace("test_x", "helper")), [])
        for base in ("TestCase", "other.TestCase", "Base"):
            with self.subTest(base=base):
                self.assertEqual(
                    late_tests(GUARD + CASE.replace("unittest.TestCase", base)), []
                )


class ScanRepoTest(unittest.TestCase):
    def test_no_late_tests_in_repo(self):
        offenders = []
        for path in sorted(Path(__file__).parent.glob("test_*.py")):
            for lineno in late_tests(path.read_bytes()):
                offenders.append(f"{path.name}:{lineno}")
        self.assertFalse(
            offenders,
            "Move unittest.main() below the test classes in " + ", ".join(offenders),
        )

    def test_portable_selection_accounts_for_each_module_and_class(self):
        # Do not import the locked runtime or enable live tests to audit CI.
        installed = {
            "test_context_checkpoint",
            "test_harbor_final_turn",
            "test_harbor_mini",
            "test_harbor_stop_transport",
            "test_harbor_worker_warmup",
            "test_offline_prompt",
            "test_pressure_recovery",
            "test_read_adapter",
            "test_static_review",
            "test_worker_menu",
            "test_tool_definitions",
            "test_worker_reasoning_loop",
        }
        separate = installed | {"test_public_pins"}  # CI runs this from a full clone.
        selected = {name.split(".")[1] for name in CASES}
        self.assertEqual(len(set(CASES)), len(CASES))
        self.assertFalse(selected & separate)
        self.assertEqual(
            selected | separate,
            {p.stem for p in Path(__file__).parent.glob("test*.py")},
            "Register new modules in tests/portable.py or document their prerequisites",
        )
        # A class-specific selection can otherwise hide a later portable class.
        omitted = {
            "test_guarded_host": "GuardedHostTests",
            "test_memory_scope": "LiveMemoryScopeTests",
            "test_prefix_warmup": "ScoredRequestTests",
        }
        partial = {name.split(".")[1] for name in CASES if name.count(".") == 2}
        self.assertEqual(partial, set(omitted))
        for module, excluded in omitted.items():
            prefix = f"tests.{module}"
            self.assertNotIn(prefix, CASES)
            declared = ast.parse(Path(__file__).with_name(module + ".py").read_bytes())
            classes = {
                node.name
                for node in declared.body
                if isinstance(node, ast.ClassDef)
                and any(_is_test_case_base(b) for b in node.bases)
            }
            self.assertIn(excluded, classes)
            self.assertEqual(
                {name.split(".")[2] for name in CASES if name.startswith(prefix + ".")},
                classes - {excluded},
            )
