"""Run fresh file comparisons inside the disposable COBOL audit container."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

FILES = ("ACCOUNTS.DAT", "BOOKS.DAT", "TRANSACTIONS.DAT")
# Each row starts from the same two-account ledger and an existing transaction.
CASES = {
    "ordinary_append": ("A001", "A002", 7),
    "wrong_owner": ("A002", "A001", 7),
    "missing_buyer": ("Z999", "A002", 7),
    "self_transfer": ("A002", "A002", 7),
    "unsigned_underflow": ("A001", "A002", 12),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("implementation", choices=["cobol", "python"])
    parser.add_argument(
        "--short-input",
        action="store_true",
        help="also run the exploratory 15-byte purchase suggested by the public starter",
    )
    args = parser.parse_args()
    app = Path("/app")
    src = app / "src"
    src.mkdir()
    data = app / "data"
    data.mkdir()
    shutil.copyfile("/fixtures/program.cbl", src / "program.cbl")
    if args.implementation == "cobol":
        subprocess.run(
            ["cobc", "-x", "-o", "/tmp/reference", src / "program.cbl"], check=True
        )
        argv = ["/tmp/reference"]
    else:
        shutil.copyfile("/fixtures/program.py", app / "program.py")
        argv = ["python", "/app/program.py"]
    results = {}
    inputs = {
        name: f"{buyer}{seller}K001{amount:010}".encode()
        for name, (buyer, seller, amount) in CASES.items()
    }
    if args.short_input:
        inputs["short_input"] = b"A001A002K001007"
    for name, record in inputs.items():
        (data / FILES[0]).write_bytes(
            f"A001{'One':20}0000000010A002{'Two':20}0000000020".encode()
        )
        (data / FILES[1]).write_bytes(f"K001{'First Book':20}A002".encode())
        (data / FILES[2]).write_bytes(b"K0020000000003A001A002")
        (src / "INPUT.DAT").write_bytes(record)
        result = subprocess.run(
            argv,
            cwd=app,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        results[name] = {
            "exit": result.returncode,
            "sha256": {
                file: hashlib.sha256((data / file).read_bytes()).hexdigest()
                for file in FILES
            },
        }
    print(json.dumps(results))


if __name__ == "__main__":
    main()
