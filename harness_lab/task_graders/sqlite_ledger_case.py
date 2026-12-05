"""Observe SQLite-equivalent ledger spellings and compare both in the outer grader."""

from pathlib import Path

from harness_lab.task_graders.sqlite_migrations import _cli


def check_ledger_spelling(gate):
    driver = Path(__file__).with_name("sqlite_ledger_case_probe_v2.py")
    case = gate.case(
        "migration_ledger_case_equivalence",
        {"probe/driver.py": driver.read_bytes()},
        "python -I -S probe/driver.py",
    )
    expected_plan = {"applied": [1], "pending": [], "target": 1}
    _cli(
        gate,
        "migration_ledger_case_equivalence",
        case,
        {"schema_migrations": expected_plan, "SCHEMA_MIGRATIONS": expected_plan},
    )
