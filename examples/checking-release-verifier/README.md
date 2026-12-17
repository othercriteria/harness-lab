# Checking the release-channel verifier

The JavaScript [task](../../tasks/release-channel/public/task.md) asks for the highest currently published build in an unordered export. A later revision can withdraw or reinstate a build. See the [working ladder](../../docs/ladder.md) for the selected recipe and ceiling. The [original pilot](../../results/release-channel-pilot-001.json) used a different recipe and earlier verifier.

## What the Verifier can distinguish

We checked nine implementations against the same public contract. A local Worker
proposed mistakes from the public files. The Maintainer reviewed the rules,
removed duplicates and sealed executable examples and independent witnesses before
scoring. Each witness called the candidate on ordinary mutable records and checked
the return, record values and array member identities. Canonical and witness
expectations stayed outside the candidate process. [Frozen panel](panel.json) · [Results and provenance](../../results/release-channel-sensitivity-001.json)

| Behavior | Public tests | Canonical v1 | Canonical v2 |
| --- | --- | --- | --- |
| Reference solution | Pass | Pass | Pass |
| Replace a saved record on an equal revision | Pass | Pass | Pass |
| Treat any past publication as current (starter) | Fail | Fail | Fail |
| Keep the first record seen for each build | Pass | Fail | Fail |
| Keep the last record seen for each build | Fail | Fail | Fail |
| Sort the caller’s array in place | Pass | Fail | Fail |
| Cache a derived flag on the caller’s records | Pass | Pass | Fail |
| Fold channel names to lowercase | Pass | Pass | Fail |
| Compare builds as decimal strings | Pass | Pass | Fail |

The equal-revision variant is valid because ties agree on state. Two of
Worker’s descriptions reduced to “ever published” and count as one mistake.
Version 1 caught in-place sorting because Node threw on a frozen array.
The non-strict cache assignment silently did nothing on a frozen record. On a
mutable record it left an extra property, even though the function returned the
right build.

Version 2 exercises both input forms in one isolated Node invocation and
checks the caller’s array and records after the mutable call. Two added cases
distinguish `9` from `10` under numeric ordering and `stable` from `Stable` under
exact channel matching. All 18 archived submissions passed the revised checks in
CPU replay. Their original timings, scores and handoff judgments still describe
the original campaign. The seven selected mistakes measure only these examples.

On the configured workstation, replay the panel in the development shell. Choose
a new output directory for each invocation.

```sh
python examples/checking-release-verifier/replay.py /tmp/release-panel-v2
```

For a v1 comparison, pass `--task` with the `tasks/release-channel` directory
from revision `6b774adc5dd52fceaf3b1544b700cb15c78dc517`. The replay writes
individual sandbox receipts and a matrix, and flags changes to either published
result. No model or GPU is required.

## Run the same task in Harbor

The [Harbor package](../harbor-release-channel/README.md) stages version 2 from the frozen fixtures and grades the transferred workspace in a fresh container.
