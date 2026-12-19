# Chess moves from a table of regex substitutions

[Run receipts](../../results/harbor-regex-chess.json) · [Independent check](audit_regex_chess.py) · [Harbor setup](README.md#set-up-a-task-by-name)

In Terminal-Bench 2.1’s `regex-chess`, a program can generate the solution, but the submitted artifact is just a JSON table. The consumer runs each regex replacement once in sequence on a chess position in FEN notation. The resulting lines must give every legal successor for White, with promotions restricted to queens. The table must fit in fewer than 100,000 pairs and under 10 MB.

## Glimmer got to a working example and missed a knight check

Worker used Muse Glimmer 1.5 INT4 with DFlash-2, high effort and a 32K context. It submitted after 1,250.7 seconds. Harbor spent 62.6 seconds verifying the artifact and awarded **zero**. The size test and the Immortal Game passed. The other two games failed. The final 8,032-pair table also passed the 18 public game checks and all nine independent positions described below. The handoff accurately described the public and targeted checks and disclosed a difference in output ordering.

Both failures involved a knight checking White. The generated filter treated every attack like a sliding piece’s attack, demanding empty squares along the way. In one game a black knight on e2 checks a king on g1. The filter mistakenly treats b1 as an intermediate square because it lies halfway between the two indices in a flattened board. Moving a rook to b1 then appears to answer the check.

For a diagnostic replay, we changed only the 359 knight attack filters that required an empty intervening square. In a disposable copy, we replaced the literal-dot test (`\.`) with a wildcard (`.`) in those filters. All four upstream tests passed in 101.51 seconds. This repair used verifier feedback and earns no credit for Worker.

A separate exploratory sample of the original table found a similar miss on one of 42 positions, with two extra successors. We played six games from the initial position with Python 3.13, chess 1.11.2 and a single `random.Random(261219)` choosing from `list(board.legal_moves)` for 96 plies per game. We checked after 8, 20, 32, 48, 64, 80 and 94 plies. The miss came after 32 plies in the fourth game.

### Which budget got tight?

Glimmer spent 19,275 tokens on its second request and checkpointed soon after, before writing any files. It later regenerated a [rejected scratch-file write](https://github.com/othercriteria/harness-lab/issues/444). At one checkpoint it mistook three output rows for a successful match on the example. Later it identified the missing queen move and fixed it. During the last context window it repaired castling rights, fixed en passant input parsing and passed the supplied checker.

The attempt used 82 requests, 86 tool calls, eight resets and 115,095 of 131,072 generation tokens. Just 1,574 tokens fit at the start of the final request, despite over half of the 3,600-second agent allowance remaining. Worker finished voluntarily. A larger budget might have helped it test more cases, though it had no feedback identifying the remaining bug.

## What counts as a match?

The four upstream tests check the table size and replay three games, making 108 position checks including repeated starting positions. The public checker and upstream tests check membership and length separately. For two legal moves A and B, returning A twice can pass both checks. The fallback for en passant can also accept a spurious target square. And even an empty string splits into one line, so the required consumer cannot represent a position with zero legal moves.

We kept the benchmark unchanged. Before running Worker we selected nine positions with moves, covering 106 expected successors. They include castling through attack, a promotion capture, a pinned rook, double check and an en passant capture that would expose the king. The [extra check](audit_regex_chess.py) maps each line back to a legal move, then counts missing moves, invalid rows and duplicates. It ignores order and counter values. It accepts an en passant square after a double pawn push under either standard convention, always recording the target or recording it only when a legal capture exists. The two spellings still count as one move. These cases cannot establish general correctness.

## A useful control for verification time

The upstream reference earned full reward. The unchanged workspace and a scripted Worker transfer control both scored zero. A fresh hosted reviewer saw only the instructions and public checker and sealed an independent generator before receiving any feedback. Its first table passed all four tests. Both tables matched all nine extra positions.

| Table | Pairs | Bytes | Upstream pytest seconds |
| --- | ---: | ---: | ---: |
| Upstream reference | 40,460 | 2,618,134 | 366.94 |
| Blind first submission | 135 | 46,284 | 0.59 |

The blind solution pads ranks to prevent wrapping, copies the board with a different source square marked on each line, and applies a small set of fixed-distance rules across the lines. The consumer pays for every pair on every input. Table design can dominate the cost of testing even when both tables earn full marks. The timings are single observations from the test runner. The blind control ran directly in the isolated verifier image, outside Harbor’s orchestration and without its reporting plugin arguments. This is not a model speed comparison.

## Recheck a saved table

Prepare `regex-chess` with [the setup command](README.md#set-up-a-task-by-name), set `root` to the prepared panel and `trial` to a scored trial directory under `$root/trials`. Use a regular file from the collected artifacts. Run from the Lab checkout.

```sh
image=$(jq -r .verifier "$root/build/regex-chess/images.json")
docker run --rm --init --pull never --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --cpus 1 --memory 2g --memory-swap 2g \
  --pids-limit 64 --ulimit cpu=150 \
  --mount "type=bind,src=$trial/artifacts/app/re.json,dst=/app/re.json,readonly" \
  -i "$image" timeout 165 python3.13 -IB - < examples/harbor-terminus/audit_regex_chess.py
```

The audit exits nonzero on a discrepancy. A timeout leaves the audit incomplete. Keep its result separate from the Harbor reward.
