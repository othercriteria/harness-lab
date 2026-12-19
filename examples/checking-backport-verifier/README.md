# Replay the two-branch Git backport reference

From the repository root in the configured Lab shell, run the replay with a fresh output directory.

```sh
.venv/bin/python examples/checking-backport-verifier/replay.py /tmp/backport-reference-v7
```

This CPU-only check restores the public starter, fetches the two sealed reference commits from an incremental bundle, and runs the public tests on each tip. The Git verifier then independently checks the graph, handoff revisions, canonical suite and observed behavior. Git operations and candidate Python run in the Lab sandbox. The caller retains the receipts in the output directory. [Workstation requirements](../../docs/operations.md)

The positive reference came from a fresh reviewer who saw the public task and starter. On legacy, the parser raises an exact built-in `ValueError` and attaches a private token to that instance. The service inspects the exception’s stored attributes and checks the token by identity. A third-party exception’s fallback for missing attributes cannot supply that token. On stable the reference preserves the release’s dedicated exception type. Both tips passed 9 public tests and 19 canonical tests each, plus the external behavior check. [Reference commits](../../tasks/git-config-backport-dual-public-tests/private/reference-handoff.json)

## What revision 7 catches

A third-party writer with only a `write(stream)` method can raise an unrelated `ValueError`. Each release must call it once and propagate the same exception object. Some solutions checked a private marker on the error. Even `getattr(error, marker, False) is True` can misclassify the failure if the exception supplies its own default for missing attributes.

The probe tries an ordinary exception and two subclasses. One returns `"unspecified"` for missing attributes, the other returns `True`. The probe reports call count and exception identity, or the returned status if the service swallowed the error. The outer verifier compares JSON values with exact types. The ladder requires both canonical and behavioral checks to pass.

The replay also introduces the marker mistake on stable alone and updates the handoff to point at that commit. The public tests and both canonical suites still pass. In `stable-negative/git-verification/summary.json`, look for `behavioral.passed` set to `false`. Only stable's `boolean_default` differs. It returned `false` instead of raising. The top-level `passed` covers the canonical suites.

## What changed on saved submissions

| Archived submissions | Passed all artifact checks under v5 | v6 | v7 |
| --- | ---: | ---: | ---: |
| Ten progress-confirmation seeds, 16810–16819 | 6/10 | 0/10 | 0/10 |
| Five ladder seeds, 14660–14664 | 5/5 | 1/5 | 1/5 |
| Glimmer high, 42701 | — | 1/1 | 0/1 |
| Inkling variable-loop, 19903 | — | 1/1 | 0/1 |

Revision 6 added the ordinary and string-default checks. Ten legacy implementations converted the string-default exception to status 2. Four others had already failed canonical checks. Seed 14664 passed both revisions.

Revision 7 added the boolean default on both branches. We deliberately selected the last two submissions because source review had already spotted the bug. Both returned status 2 on legacy. All 17 stable implementations handled the boolean case correctly. The sealed reference passed both fixtures and the stable-only negative control passed only the older one.

These are isolated CPU regrades. The brief, starter and public tests are unchanged. Timings and original review decisions stand. The blind reviewer’s question about an independently created stable `InvalidWriteError` remains open. These checks exercise unrelated `ValueError` objects.

[Revision 7 receipts](../../results/git-backport-evaluator-v7.json) · [Revision 6 receipts](../../results/git-backport-evaluator-v6-001.json) · [Original selection study](https://github.com/othercriteria/harness-lab/blob/619daa2ac66ac3af14d5cef0e4a4530400c92f0b/docs/serial-selection.md#what-the-git-reviewer-found)
