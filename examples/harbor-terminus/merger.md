# Multi-source data merger

Run the usual CPU preparation from the Lab development shell and initialized Worker environment.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" multi-source-data-merger
```

The pinned Terminal-Bench package supplies the original brief, public inputs, solution and verifier assertions. The agent image contains Python 3.11, pandas 2.2.3 and PyArrow 17.0.0. The separate verifier uses the pinned CPython 3.13 image. Its 12 Linux amd64 wheel hashes cover the four direct upstream requirements and their dependencies. Preparation downloads the wheels before installing them without network access. The 900-second agent and verifier limits come from the task manifest. [Dependency lock](merger-verifier-linux-amd64.txt)

Harbor transfers `/app/merged_users.parquet` and `/app/conflicts.json`. Its conventional `/logs/artifacts` directory explicitly excludes all entries. The reference should receive reward 1. The unchanged workspace and the scripted Worker marker should each receive reward 0. On the scripted control, `control-transfer.json` records the edited marker as read inside the verifier. [Overlay declaration](overlays.toml)

For any completed trial, run the supplemental audit through Docker with the controller.

```sh
python examples/harbor-terminus/audit_merger.py "$HARBOR_SMOKE_ROOT/trials/$TRIAL_NAME"
```

The controller copies the two bounded regular files into a fresh directory and passes them read-only to an offline container running the trial's sealed verifier image ID. The checker reads the Parquet and JSON as data. Its receipt includes the checker and artifact hashes, agreement on all four users’ required values and types, and agreement on all three conflicts including values from every source. Row, column and conflict order are free. The status field is optional. When present, the checker verifies its string type and the literal statuses in the primary input. The brief leaves string labels for boolean flags in the remaining inputs unspecified.

In admission controls, the unchanged upstream assertions gave reward 1 to four altered submissions. One had an incorrect email for user 103, another omitted the email conflict, another changed the secondary value in the name conflict, and the fourth stored IDs as floating-point numbers. The supplemental audit rejected each case. Both checks accepted a reference variant with reversed row and conflict order and the optional status column omitted. Keep the upstream reward and the supplemental verdict separately. [Admission receipt](../../results/harbor-merger-admission.json) · [Controlled fixtures](../../tests/fixtures/harbor_merger_variants.py) · [Audit implementation](check_merger.py)
