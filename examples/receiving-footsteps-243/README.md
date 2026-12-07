# Receiving the Footsteps decision-count fix

A movement-only final turn opens automatically. Footsteps asked whether the efficiency audit could exclude that opening while still counting a player's proposed step and vote. The receiving maintainer owns the decision to take the patch. Follow the linked issue and its pull request for discussion, corrections and the eventual disposition. This directory records the proposal as sent. [Footsteps #243](https://github.com/othercriteria/footsteps/issues/243)

| Reviewed record | Base | Proposed tree |
| --- | --- | --- |
| One seat, blocked EXIT | One spurious choice | Zero choices |
| Adjacent EXIT, proposed step and Yes vote | Three choices | Two choices, the proposal and vote |
| Legacy Crossing game | Automatic draws excluded | Automatic draws excluded, subsequent placement counted |

Inkling 2 Mini supplied the one-line fix and exercised the audit with temporary game and timing files. The Maintainer kept the production edit and rewrote the regression to exercise the decision iterator directly using the repository’s record constructor and Crossing fixture. The independent three-case check passed on the Worker submission and on the Maintainer’s revised tree. On the original base it failed the two final-turn cases and passed the legacy Crossing control. The revised regression failed on the two final-turn cases when paired with the original implementation. All 259 discovered tests, Ruff lint and formatting, and the Crossing CLI replay passed on the proposed tree. The change covers counting. Historical published measurements were left in place. [Base check output](base-check.txt) · [Reviewed check output](reviewed-check.txt) · [Model, job and content identities](receipt.json)

## Reproduce from the receiving side

Use Python 3.13 and a disposable Footsteps checkout. Set `packet` to the absolute path of this directory. Once you have the base Git object and this packet, the commands work offline. Run the base check first. Its adjacent and blocked assertions should fail, and its legacy assertion should pass.

```sh
git switch --detach b2a3e4156ea318bdf691f6d55c8a91c613c795ec
python3 -I -S "$packet/check.py"
```

From that clean base, apply the reviewed patch in the disposable checkout. Check the tree identity before interpreting the results. All three checks should now pass.

```sh
git apply --index "$packet/reviewed.patch"
test "$(git write-tree)" = 713ad223478b3b9f23c1d4af408421f4676edd7d
python3 -I -S "$packet/check.py"
python3 -m unittest discover -s tests -p test_efficiency_audit.py -v
```

If the PR head has a different tree, compare the revisions and rerun the relevant checks on that head. Post objections on the receiving PR and identify the revision you examined. The original patch includes Footsteps source under its [MIT license](FOOTSTEPS-LICENSE.txt).
