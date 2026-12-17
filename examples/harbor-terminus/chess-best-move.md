# Reading a chessboard through a shell

[Terminal-Bench 2.1’s chess task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/chess-best-move) asks for White’s best move from a PNG. If several moves win, it asks for one per line. Worker receives the instruction as text. It can write programs to inspect the file, but the model never receives an image attachment.

## What counts as a win?

A fresh reviewer saw only the public prompt and image. The reviewer read “best” as the shortest forced win, found two immediate checkmates and flagged the ambiguity about slower wins. The sealed first answer passed in the isolated verifier. This was a check on the interpretation. The reviewer could see the image directly.

We independently enumerated all six legal checks from the board generator’s position. Exactly two leave Black without a reply. Removing castling rights leaves the same checks and replies. One mate uses a queen, even though the upstream test comment describes both as pawn moves. The executable assertion uses the right coordinates.

The test splits on whitespace and compares the sorted tokens. A single line with both moves earns full reward. We checked the submitted lines separately and reviewed each Worker’s account of the board. These checks establish the shortest mates. We did not classify every slower continuation.

## Offline setup

Run `poe harbor-setup "$HARBOR_SMOKE_ROOT" chess-best-move` in a fresh experiment directory following [the Harbor guide](README.md#set-up-a-task-by-name). The [overlay](overlays.toml) keeps the public prompt, PNG and Python assertions unchanged. It moves the upstream solution’s Stockfish, NumPy and python-chess installs into the agent image for all solvers. Pillow and the drawing font already ship with the task. The separate offline verifier receives `/app/move.txt`. Workers have no access to the reference solution, generator source or verifier tests through the task workspace.

The reference earned 1. The empty workspace and scripted transfer earned 0, with the scripted marker delivered. We discarded an earlier controls-only preparation from the comparison because two Python distributions installed overlapping files. Every scored attempt uses the corrected image with `python-chess==1.2.0` alone providing the chess module.

## Three attempts at the same position

**One correct answer, no fully accurate handoff.** We ran one warm Worker attempt per recipe at seed 24027 with 32K context. Each had 900 seconds for the agent, 256 requests, 256 tool calls, 131,072 generated tokens and up to eight context resets. The separate verifier had its own 900 seconds. Trial time includes environment setup, export and cleanup. Model loading and prefix warmup are separate. [Frozen inputs, controls, timings and review](../../results/harbor-chess-best-move.json)

| Worker | Requests | Tools | Resets | Agent | Verifier | Trial | Reward |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Swift Inkling | 50 | 49 | 3 | 610.9 s | 6.1 s | 633.8 s | 1 |
| Stock Inkling | 122 | 118 | 8 | 781.9 s | 5.8 s | 805.3 s | 0 |
| Varloop | 212 | 209 | 8 | 677.9 s | 5.9 s | 701.9 s | 0 |

### Swift Inkling got the moves right on the wrong board

Swift located all 25 pieces by color and position. It printed ASCII silhouettes, compared masks and tried matching pieces rendered in DejaVu Sans. Its font listing included the task’s Noto font. One request used all 10,276 remaining reply tokens without calling a tool. After a retry and a checkpoint, the model kept working on the uncertain shapes.

Swift eventually added a white pawn on an empty square when transcribing the position. Its third checkpoint called the board validated and advised against decoding it again. The chess library accepted the position as legal. That check could not establish that the board matched the image.

The extra pawn survived into the final handoff. We replayed the reported position and the original board. They have the same two immediate mates. A bounded engine search also suggested an alternative that moves the nonexistent pawn. The submitted answer was correct, but the handoff overstated what Swift verified.

Three calls to a homemade Stockfish driver consumed 260 seconds. The reader waited for a line equal to `bestmove`, while the engine appended the actual move. Swift reduced search depth twice. During the third call, Python and Stockfish were both waiting on pipe reads at 43 and 46 seconds. A revised reader matched the prefix, and a depth-10 probe returned in 0.15 seconds. Swift then checked several engine lines and enumerated the legal moves.

Two follow-ups came from that trace. [Command CPU time](https://github.com/othercriteria/harness-lab/issues/338) could help distinguish a blocked process from expensive computation. [Container shutdown](https://github.com/othercriteria/harness-lab/issues/339) accounted for 10 seconds of the 11.7-second gap between the agent and verifier phases.

### Stock Inkling ran out of room before it ran out of time

Stock’s first checkpoint preserved correct array indices and translated several of them to the wrong ranks. The second got the occupied squares right but assigned two white pawns to Black. It later recovered the correct locations and colors of all 25 pieces. Several attempts to identify the shapes used DejaVu Sans. The model noticed the font mismatch and continued comparing ASCII silhouettes.

Of eight resets, five retained a summary. One checkpoint exhausted its reply allowance and lacked room for repair. Two resets had too little room to request a summary at all. Stock revisited archived messages and saved scripts in `/tmp`, but never submitted a file.

Worker reported `RepeatedFormatError`. The final three calls had only 395, 344 and 293 tokens available for their replies. All three stopped for length. The agent had about 118 seconds left. The separate verifier ran and returned a valid zero for the missing file.

### Varloop lost eight pieces, recovered them and still had no black king

Varloop’s first checkpoint had the right occupancy. Its next scan looked only for dark pixels on light squares and bright pixels on dark squares. That dropped four black pieces on dark squares and four white pieces on light squares. The next checkpoint faithfully recorded just 17 pieces.

A later scan recovered all 25, but the model still misidentified several pieces. It assigned the black king’s shape to a queen. The library reported the missing king. The [repeated-action reader](repeated-actions.md) found nine identical commands with the same result at the end, spanning 44 seconds. Varloop ran out of context after eight resets, all with summaries. It left no answer.

## What to take from the traces

All three Workers got the locations and colors right at some point. Each subsequently lost or changed information. A better test of recovery here would compare a machine-readable board saved by the scanning program with the position actually sent to the chess library. A piece count alone would have exposed Swift’s error. A check for one king per side flagged a problem for Varloop, but recognizing the contradiction did not resolve it.

These are three attempts on one public puzzle. They show ways an image-to-text workflow can fail. They do not establish a model ranking or whether the models had seen the puzzle before.

The original Worker records mix the actual 900-second limits with descriptive notes inherited from a 720-second Git task. We checked the prompt and timing records. New Harbor configurations omit the inherited commentary. [Issue #340](https://github.com/othercriteria/harness-lab/issues/340) tracks the distinction between reply length and format failures.
