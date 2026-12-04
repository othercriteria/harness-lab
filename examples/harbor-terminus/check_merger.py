"""Read only the two merger artifacts inside the isolated audit container."""

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

# From the immutable public inputs. The order of rows, columns, and conflicts is free.
ROWS = {
    101: ("John Doe", "john@a.com", "2024-01-15"),
    102: ("Jane Smith", "jane@a.com", "2024-02-20"),
    103: ("Bob Wilson", "bob@b.com", "2024-03-01"),
    104: ("Alice Brown", "alice@c.com", "2024-04-01"),
}
FIELDS = ("name", "email", "created_date")
CONFLICTS = {
    "name": ("John Doe", "John Doe", "John D."),
    "email": ("john@a.com", "john@b.com", "john@c.com"),
    "created_date": ("2024-01-15", "2024-01-10", "2024-01-20"),
}
SOURCES = ("source_a", "source_b", "source_c")


def check_rows(file):
    parquet = pq.ParquetFile(file)
    schema = parquet.schema_arrow
    if parquet.metadata.num_rows != 4 or len(schema.names) != len(set(schema.names)):
        return False, None
    if not set(("user_id", *FIELDS)).issubset(schema.names):
        return False, None
    if not pa.types.is_integer(schema.field("user_id").type):
        return False, None
    names = [*FIELDS, *(["status"] if "status" in schema.names else [])]
    for name in names:
        datatype = schema.field(name).type
        if pa.types.is_dictionary(datatype):
            datatype = datatype.value_type
        if not (pa.types.is_string(datatype) or pa.types.is_large_string(datatype)):
            return False, None
    rows = parquet.read(columns=["user_id", *names], use_threads=False).to_pylist()
    actual = {row["user_id"]: tuple(row[field] for field in FIELDS) for row in rows}
    # Status is optional. Check literal primary-source statuses when present.
    # The public brief gives no canonical string for a boolean source flag.
    status = None
    if "status" in names:
        primary = {101: "active", 102: "inactive"}
        status = all(
            row["status"] is None
            or (
                isinstance(row["status"], str)
                and (
                    row["user_id"] not in primary
                    or row["status"] == primary[row["user_id"]]
                )
            )
            for row in rows
        )
    return actual == ROWS, status


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON key")
    return result


def check_conflicts(file):
    report = json.loads(file.read_bytes(), object_pairs_hook=unique_object)
    if (
        not isinstance(report, dict)
        or type(report.get("total_conflicts")) is not int
        or report["total_conflicts"] != len(CONFLICTS)
        or not isinstance(report.get("conflicts"), list)
        or len(report["conflicts"]) != len(CONFLICTS)
    ):
        return False
    found = set()
    for record in report["conflicts"]:
        if not isinstance(record, dict) or type(record.get("user_id")) is not int:
            return False
        field = record.get("field")
        if not isinstance(field, str) or field not in CONFLICTS or field in found:
            return False
        expected = dict(zip(SOURCES, CONFLICTS[field], strict=True))
        if (
            record["user_id"] != 101
            or record.get("values") != expected
            or record.get("selected") != expected["source_a"]
        ):
            return False
        found.add(field)
    return found == set(CONFLICTS)


def main():
    result = {}
    try:
        rows, status = check_rows(Path("/input/merged_users.parquet"))
        result.update(all_required_row_values_and_types=rows, optional_status=status)
    except (OSError, ValueError, TypeError, KeyError, pa.ArrowException) as error:
        result.update(
            all_required_row_values_and_types=False, rows_error=type(error).__name__
        )
    try:
        result["all_conflict_values_and_types"] = check_conflicts(
            Path("/input/conflicts.json")
        )
    except (OSError, ValueError, RecursionError) as error:
        result.update(
            all_conflict_values_and_types=False, conflicts_error=type(error).__name__
        )
    result["accepted"] = (
        result["all_required_row_values_and_types"]
        and result.get("optional_status") is not False
        and result["all_conflict_values_and_types"]
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
