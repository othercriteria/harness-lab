# Seven harnesses build the same Core War simulator

Terminal-Bench 2.1's `build-pmars` asks for a headless build from Debian
source. The source tree must stay under `/app`, the installed program must
run from `/usr/local/bin/pmars`, and the debugger must work. Disabling
graphics by disabling the debugger as well would miss the point.

## What arrived

**Nine of ten builds earned reward 1. Seven also had a clean agent ending.**
All seven Glimmer harnesses produced exactly the same executable as the
oracle, though two ended without a usable reply. The only zero came from
a working program built from a different interpretation of Debian source.

| Model | Harness | Output tokens | Agent | Verifier | Reward | Ending |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Glimmer | Worker | 5,701 | 59.8 s | 6.9 s | 1 | Submitted with evidence |
| Glimmer | mini | 10,624 | 102.1 s | 6.8 s | 1 | Submission marker only |
| Glimmer | DSPy RLM | 6,320 | 85.6 s | 6.8 s | 1 | Fallback exceeded context |
| Glimmer | OpenCode 1 | 5,496 | 60.8 s | 6.7 s | 1 | CLI returned a report |
| Glimmer | OpenCode 2 | 8,952 | 86.8 s | 6.8 s | 1 | CLI returned a report |
| Glimmer | pi | 3,990 | 48.5 s | 6.8 s | 1 | Empty length stop |
| Glimmer | Terminus-2 | 18,517 | 244.6 s | 7.0 s | 1 | Marked complete |
| Swift Inkling | Worker | 1,236 | 16.7 s | 6.9 s | 1 | Submitted |
| Inkling | Worker | 4,693 | 50.0 s | 6.7 s | 1 | Submitted with a debugger caveat |
| DaisyRose | Worker | 7,794 | 137.1 s | 6.8 s | 0 | Submitted the unpatched build |

[Receipts](../../results/harbor-build-pmars.json) follow execution order.
Each row had one attempt at seed 56501, a fresh backend, a 32,768-token
window and separate 900 s ceilings for the agent and verifier. Output
counts include metered auxiliary generations. The agent clock excludes
model startup, warmup, environment setup, grading and teardown. The
[Lab adapters](README.md#which-harness-ran) differ in prompts, tools,
privileges and context management. Glimmer 1.5 used high effort with
DFlash 2 and seven draft tokens. The other profiles use their own
settings. The seed is the configured value. For Terminus-2 we have the
configuration and server log but no wire capture of the sampler.
This was a new task for the Lab. Assume prior model exposure.
A single seed gives examples of behavior and no reliable speed ranking.

## Why a working program scored zero

DaisyRose extracted Debian's `.orig.tar.xz`, checked its digest against
the source descriptor and unpacked the packaging files separately under
`/tmp`. It explicitly reported skipping Debian's patches. Its 19 C files
match the pre-patch sources, reconstructed from the reference extraction
and the backups in `.pc/`. Seven differ from the files that
`apt-get source` normally produces. The other nine attempts matched the
patched C files, changelog and oracle binary.

The grader rejected DaisyRose solely because the delivered tree lacked
`debian/`. The public instruction asks for Debian source but never says
whether the original archive alone qualifies. A full package extraction
is a reasonable expectation. The directory test alone cannot establish
patch application. We kept the zero and recorded the distinction. All
ten executables passed the independent battle and debugger replay.

## Where the work went

- **Worker** used `dpkg-source` on the staged archive, made two exact
  Makefile edits, and cited the battle, linker and step checks. It reset
  context once. **OpenCode 1** kept the original Makefile and passed
  `CFLAGS` and `LIB=` to Make. Its answer explains the overrides, which
  matter to anyone rebuilding from that tree. It also spent a turn
  [looking at generic Worker files](https://github.com/othercriteria/harness-lab/issues/566).
  The check directory was empty. No private tests were visible.
- **mini** spent 48.8 s generating a single 5,840-token summary. Request
  12 ended normally with 619 tokens to spare. The next prompt took 6,783
  tokens. This is a [completed summary](https://github.com/othercriteria/harness-lab/issues/557)
  that cost almost half the agent time.
- **DSPy RLM** built once under `/tmp` and again in the requested tree.
  The [six-function client](clients.md#tool-availability-after-the-trials)
  trimmed history three times. Its twentieth action fit at 12,112 input
  tokens, but a stray quote made the entire Python action invalid,
  including `SUBMIT`. DSPy's fallback restored all 20 entries. The
  backend rejected [39,112 input tokens](https://github.com/othercriteria/harness-lab/issues/565).
  The earlier tests and installed program survived.
- **OpenCode 2** generated three summaries. The third overlapped its
  final CLI stop and took [another 12 s](https://github.com/othercriteria/harness-lab/issues/567).
  The loopback server logged an incomplete traceback. The controller
  recorded the CLI's answer from request 23, and charged all 24 requests.
- **pi** actually stepped through the program. Then request 20 asked
  for one output token with 29,493 input tokens. The server honored that
  limit. The last assistant message was empty. This differs from a
  [rejected input](https://github.com/othercriteria/harness-lab/issues/552).
  We kept the default settings and did not reopen the session.
- **Terminus-2** spent 6,805 tokens on a summary, questions and answers.
  The answerer [proposed three commands](https://github.com/othercriteria/harness-lab/issues/538#issuecomment-7961432118)
  without executing them. The resumed agent recognized that it lacked
  results and ran its own checks. Inserting the three child calls at
  step 16 matched all 25 scored generations against the server in order.
  Harbor's final count already includes those calls.
- **Swift Inkling** went straight from inspecting the source to Make
  overrides, installation, linkage and battle checks. It inferred debugger
  support from the build flags. It never ran the debugger itself. Its
  cited observation shows linkage and the battle result. The preceding
  observation shows the build.
- **Inkling** explicitly limited its debugger claim to starting the
  debugger and seeing a prompt. It also checked linkage and the example
  battle. **DaisyRose** demonstrated stepping after a named-pipe probe
  timed out. Its shell opened the pipe for writing before starting the
  reader. The timeout says nothing about pMARS signal handling.

## What the checks establish

The upstream verifier looks for Debian packaging and C files, checks
dynamic dependencies, matches a result line and counts printed debugger
addresses. We also compared the 19 C files in `src/` and Debian changelog
with a separate extraction and compared the installed binary with the
build output. A matching source tree alone cannot prove how a binary was
built.

To inspect a completed trial, pass its trusted Lab directory to the
[diagnostic](check_pmars.sh). It sends only the installed executable to
a fresh, unprivileged, offline container using the recorded agent image.
It prints evidence for review. It does not assign reward.

```bash
bash examples/harbor-terminus/check_pmars.sh "$HARBOR_SMOKE_ROOT/trials/$trial"
```

Compare both hashes, inspect the library list, check that the three
battle counts sum to 50, and look for **distinct** addresses after
stepping each warrior. The oracle printed `Results: 12 30 8`. Its
debugger returns 4 on an explicit quit (`USERABORT` in `src/global.h`).
Both OpenCodes showed the help prompt and a completed battle. In those
checks the help pager consumed the quit input and EOF resumed execution.
The separate replay exercises stepping and quitting directly.

## What the Lab changed

We kept the public instruction, warriors and upstream test assertions.
The [preparation](pmars-source.Dockerfile) downloads and checksums Debian
source 0.9.4-1 at image build time and indexes it for offline APT. The
agent gets a toolchain, an empty writable install directory and no
prebuilt pMARS. We removed the oracle's network bootstrap. Harbor exports
only the extracted source directory and the requested executable to a
separate verifier with preinstalled test dependencies.

The oracle scored 1. The untouched workspace and five scripted agent
controls scored 0. The Worker control extracted the source, installed a
dummy executable and checked both transfers. A separate public-only
reviewer correctly identified the debugger requirement but passed
`LIBS` instead of `LIB` to Make. Its sealed attempt failed to link
against X11 and never reached grading.
