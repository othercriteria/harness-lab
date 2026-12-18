# How much does a passing ELF extractor tell us?

Terminal-Bench 2.1’s `extract-elf` asks for a Node.js program that reads a compiled C binary and prints a JSON address-to-integer map. The brief gives an example and requires at least 75% coverage with no wrong values. Which addresses count turns out to matter more than the mechanics of parsing the file.

[Panel receipt and independent checks](../../results/harbor-extract-elf.json) · [Replay code](audit_elf.py)

## What the verifier sees

The verifier compiles a different C program. Its reference uses unsigned little-endian four-byte words from three sections, `.text`, `.data` and `.rodata`, at their recorded virtual addresses. It checks agreement on shared keys and requires at least 81 of the 108 reference keys on this build.

| Change to the reference output | Matched | Reward |
| --- | ---: | ---: |
| None | 108 | 1 |
| Add a zero at address zero, where the mapped ELF header reads 1179403647 | 108 | 1 |
| Flip one bit of the first shared word | 107 | 0 |

That distinction matters even for honest submissions. A program reading entire loadable segments can emit hundreds of additional words. We checked each of those against the initial segment image, including zero-fill and excluding runtime relocations. A missing zero-filled tail is compatible with a file-backed-only interpretation.

The example starts at `0x400000`. A blind reviewer treated that as a load bias for position-independent executables and omitted words whose signed and unsigned readings differ. The sealed submission matched **zero** reference keys. Subtracting the bias from the output keys after grading recovered 70 correct matches and no wrong shared values. Even then, 36 reference words had the high bit set, leaving at most 72 under that signedness policy. The unchanged upstream task is useful for studying assumptions. A local task requiring a particular representation should specify these choices.

## What the Workers delivered

One warmed Worker run per 32K profile, seed `25381`, with the task’s 900-second clock. Agent time excludes server startup and verification. These are exploratory single attempts.

| Worker | Agent | Verifier | Generated tokens | Upstream reward |
| --- | ---: | ---: | ---: | ---: |
| Inkling DSpark 7 | 153.3 s | 6.6 s | 16,782 | 1 |
| Swift Inkling DSpark 7 | 94.0 s | 6.6 s | 11,156 | 1 |
| DaisyRose MTP 2 | 781.0 s | 6.5 s | 57,150 | 0 |

On the public binary, Inkling reported 698 file-backed words. All were correct, including 625 outside the reference. Swift included two more words of zero-filled memory. Both also matched every reference word on an independently compiled executable with fixed addresses.

**A passing script mishandled 64-bit addresses.** Swift combined two 32-bit halves using JavaScript’s `high << 32` and bitwise OR. The shift count wraps to zero and the operation yields a 32-bit result. After reading the script we added a diagnostic pair built from the same C source at `0x400000` and `0x100400000`. Swift reported all 242 mapped words correctly at the lower base. At the higher one, all 242 keys fell outside the mapped word set. The pair probes generality beyond the supplied example and does not change the upstream reward.

**The failing script had the right bits.** DaisyRose used bitwise operations to build each word. It checked four positive values and reasoned that a maximum below `2^31` settled signedness. Signed 32-bit results always meet that upper bound. On the supplied binary, 48 of its 700 values were negative. On the verifier binary, all 36 disagreements differed by exactly `2^32`. In a separate diagnostic copy, replacing `word = v` with `word = v >>> 0` changed 72 matches to 108 and reward 0 to 1. The original failure stands. The brief leaves signedness open, but the claim that it made no difference was wrong.

## How DaisyRose recovered its place

Its first two checkpoints and both repairs returned only reasoning, consuming 8,192 tokens and 121.6 seconds. All 14 shell commands from tools 11 through 24 referenced `/history`. Request 24 alone spent 173.2 seconds generating 12,570 tokens without an action. Replaying that reply through the six-copy repetition detector found no trigger.

With 212 seconds left, the third checkpoint saved a useful summary. It identified the missing script, the segment layout and three test values. After one workspace check, Worker wrote the file and tested it. This gives [the repair experiment](https://github.com/othercriteria/harness-lab/issues/381) failed and successful examples in a single trace. The sequence alone cannot establish what an earlier summary would have changed.

## What the traces can hide

Each Worker tried the missing `file` utility in its first command. Inkling hid stderr and used a fallback that printed “no a.out” immediately after listing the file. It recovered by checking the directory again. DaisyRose also encountered a missing `xxd` in a pipeline that exited successfully, then used `od`.

The handoffs also deserve separate review. Inkling identified the right data word but described 20 bytes in a 16-byte dump. Swift correctly stated the numeric range, citing a check that compared strings. Its next observation had the correct numeric comparison.

## Replay a completed trial

Follow the [Harbor setup](README.md#set-up-a-task-by-name) with `extract-elf`. For a quick CPU check, use the oracle trial created by setup.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" extract-elf
python3 -BS examples/harbor-terminus/audit_elf.py "$HARBOR_SMOKE_ROOT"/trials/hx-extract-elf-oracle-*
```

Pass a single completed trial directory to replay a Worker submission instead. Use trusted Lab receipts and a local copy of the pinned agent image. Each invocation runs the returned script in a fresh offline, non-root, read-only container with temporary storage and no host mounts. Only the fixture and script bytes enter via stdin. The controller computes expected words independently from the trusted binaries. The check covers these little-endian ELF64 files only. It never executes the compiled fixtures.
