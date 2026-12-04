"""Construct one admission control in the isolated verifier from its oracle output."""

import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

base = Path("/oracle")
dest = Path("/out")
table = pq.read_table(base / "merged_users.parquet")
report = json.loads((base / "conflicts.json").read_bytes())
variant = sys.argv[1]
if variant == "wrong-unchecked-row":
    rows = table.to_pylist()
    next(row for row in rows if row["user_id"] == 103)["email"] = (
        "different@example.org"
    )
    table = pa.Table.from_pylist(rows)
elif variant == "missing-email-conflict":
    report["conflicts"] = [c for c in report["conflicts"] if c["field"] != "email"]
    report["total_conflicts"] = len(report["conflicts"])
elif variant == "wrong-secondary-value":
    next(c for c in report["conflicts"] if c["field"] == "name")["values"][
        "source_b"
    ] = "changed"
elif variant == "wrong-id-type":
    table = table.set_column(
        table.schema.get_field_index("user_id"),
        "user_id",
        table["user_id"].cast(pa.float64()),
    )
elif variant == "valid-unordered-no-status":
    table = table.drop(["status"]).take([3, 2, 1, 0])
    report["conflicts"].reverse()
else:
    raise ValueError(variant)
pq.write_table(table, dest / "merged_users.parquet")
(dest / "conflicts.json").write_text(json.dumps(report))
