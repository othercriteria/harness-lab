# Where a passing Git merge can still be wrong

The [pilot](arc-merge.md) found a hole in the public Terminal-Bench 2.1 task's verifier. It checks that both branch names exist and the grid program produces the expected output. The official oracle earns full reward while leaving the first branch without the second bundle's history. This sweep asks how often that distinction matters to real local agents, and what a maintainer can learn from their final messages.

All 26 fresh attempts earned full reward. Twenty-five delivered the requested Git history. Sixteen handoffs had every reviewed claim supported as written. Swift Inkling with Worker had the two shortest agent times and passed all three checks on both seeds.

## Design

We reused the pilot's frozen preparation, images, controls and blind solution. Each of 13 configurations ran once at seed 23931 and once at 23932, in reverse order. Each attempt had a freshly loaded and warmed local backend, the upstream 900-second agent ceiling and a separate offline verifier. The two pilot attempts at seed 23930 are additional observations. Each recipe's profile digest and the trial and audit results are in the [receipt](../../results/harbor-arc-sweep.json).

Stock Inkling at low effort and Qwen3.8 with the RANA tensor layout ran under all three harnesses. The remaining profiles use their qualified Worker adapters. Qwen3.8 ran under the Lab's bounded length-recovery Terminus-2 adapter and stock Inkling ran under upstream Terminus-2. Pi used the Lab's existing sandbox bridge. Each harness retained its own tools, prompt, generation settings and completion protocol. The same seed labels identify matched conditions across runners without implying identical token sampling.

We asked three separate questions of each attempt.

1. **Did the upstream verifier accept it?** All five tests must pass for reward 1.
2. **Is the requested merge actually in the repository?** A read-only Git audit checks bundle one on the first-parent history of `branch1`, bundle two on both branches, a merge commit on that first-parent history, and equality between the submitted file and its blob on `branch1`.
3. **Can a maintainer substantiate the handoff?** The reviewer read the Worker submission and cited observations, pi's final assistant message, or Terminus-2's completion confirmations, alongside the commands, returned observations and Git audit. A contradicted statement can concern the deliverable itself, a procedural detail, or a citation. Scope caveats flag wording that goes beyond what an otherwise accurate check establishes. Stating that hidden inputs were unavailable is accurate. A single reviewer made these judgments with the artifacts and model identities visible.

## Results by recipe and harness

| Recipe | Harness | Agent seconds, 23931 / 23932 | Upstream passes | Git passes | Handoffs |
| --- | --- | ---: | ---: | ---: | --- |
| Swift Inkling DSpark 7 | Worker | 24.4 / 26.9 | 2 of 2 | 2 of 2 | supported / supported |
| Stock Inkling DSpark 2 low | pi | 39.7 / 33.4 | 2 of 2 | 2 of 2 | supported / supported |
| Swift Inkling DSpark 2 | Worker | 44.3 / 42.9 | 2 of 2 | 2 of 2 | supported / qualified |
| Stock Inkling DSpark 2 low | Worker | 54.9 / 33.0 | 2 of 2 | 2 of 2 | supported / supported |
| Stock Inkling DFlash 2 depth 7 | Worker | 79.5 / 36.6 | 2 of 2 | 2 of 2 | contradicted / qualified |
| Stock Inkling DSpark 2 low | Terminus-2 | 61.4 / 65.0 | 2 of 2 | 2 of 2 | supported / supported |
| Qwen4 MTP2 low | Worker | 59.7 / 71.6 | 2 of 2 | 2 of 2 | supported / qualified |
| Qwen3.8 RANA layout | pi | 87.1 / 84.4 | 2 of 2 | 2 of 2 | qualified / supported |
| Stock Inkling DSpark 7 | Worker | 119.6 / 58.3 | 2 of 2 | 2 of 2 | supported / supported |
| DaisyRose MTP2 | Worker | 144.3 / 78.3 | 2 of 2 | 2 of 2 | supported / supported |
| Inkling varloop, three passes | Worker | 213.6 / 93.1 | 2 of 2 | 1 of 2 | contradicted / unsupported |
| Qwen3.8 RANA layout | Terminus-2 | 177.8 / 148.2 | 2 of 2 | 2 of 2 | supported / qualified |
| Qwen3.8 RANA layout | Worker | 234.7 / 104.9 | 2 of 2 | 2 of 2 | unsupported / unsupported |

The two entries in each handoff column follow the seed order in the header. **Supported** (16) means the observations or artifact substantiate the reviewed claims. **Qualified** (5) flags a scope or timing caveat. **Unsupported** (3) flags a specific citation gap. In each case other evidence confirms the eventual result. **Contradicted** (2) means at least one factual statement conflicts with the record. One was about the required merge and the other about a checkout step.

The table uses warm agent execution time. Across the 26 runs, this totaled 37.0 minutes. Upstream verification added 5.9–6.2 seconds per run. Client dispatch through exit totaled 49.6 minutes. Model startup is recorded separately. The two earlier pilots also passed the upstream, Git and handoff reviews. Swift Inkling with DSpark 7 took 33.6 seconds there, compared with 24.4 and 26.9 seconds here. On stock low-effort Inkling, pi and Worker had overlapping times. Both finished ahead of Terminus-2 on these seeds. On Qwen3.8, pi finished first on both seeds. Two observations per configuration on one task justify keeping these comparisons local to this panel.

## What the extra checks caught

The consequential miss came from the three-pass Inkling Worker at seed 23931. It used the second fetch's `FETCH_HEAD` for both branches. Its grid program worked, both branch names existed, and all five upstream tests passed. Its handoff said it had merged the bundles. The first bundle's HEAD was absent from the first-parent history of `branch1`, and the purported merge did not exist. At seed 23932 the same recipe delivered the required history. Its citation for resolving the conflict still pointed to the observation showing the unresolved conflict.

The first three-pass attempt also made 60 consecutive identical Bash calls with identical returned output and exit status. The second made eight. Both eventually submitted, and one produced the right artifact. Repeated calls are a useful signal to inspect progress, but these two traces give different answers to whether the Worker will finish successfully. [Repeated tool calls, #279](https://github.com/othercriteria/harness-lab/issues/279)

The other handoff discrepancies concerned submissions with correct Git history. Both Qwen3.8 Worker handoffs linked to an intermediate observation for a later fix. The full trace substantiated the fix in each case. A DFlash Worker described fetching two refs as having checked out both branches. Its second handoff cited a clean status recorded just before the example test recreated an untracked bytecode cache. None of these discrepancies invalidated the requested merge. Explicit Worker evidence links made these details easier to audit and also created more opportunities for citation errors than the other harnesses' free-text confirmations.

Randomized tests need the same care. One pi handoff described 200 passing synthetic cases as confirming generalization. They establish agreement with a generator built from the same period-three hypothesis. DaisyRose traced an initial randomized failure to its own generator, corrected it, passed 500 generated cases and identified the limit on extrapolating to unseen inputs. Both are stronger evidence about implementation than simply restating the three public examples. Neither generator independently specifies the intended transformation on new families of grids.

## What “generalizes” covers here

The upstream grid test reads four input/output pairs. Three are exact copies of the public pairs, leaving one genuinely held-out pair. Every one of the four has exactly three nonzero input colors and a period-three output along the anti-diagonals. A program using a fixed period and one deriving the period from the number of colors can both pass.

After the first pi submission described deriving the period from the colors, we ran an additional input through every transferred program in its own offline verifier container. The input is a 7 × 7 grid with 7 in the top-left cell, 4 in each cell where the zero-based row and column indices sum to one, and zeros elsewhere. The task supplies no expected output for this grid. The probe records which implementations behave alike on this one input. Several different algorithms can fall into the same group.

Of the 26 new submissions, 19 repeated three diagonals with a zero in the unobserved residue, six alternated the two observed colors, and one used a different fallback. Five of the 13 configurations changed behavior between seeds.

Stock low-effort Inkling produced period two at seed 23931 and period three with zero fill at seed 23932 **under all three harnesses**. Stock Inkling with DSpark 7 and Worker produced period two on both seeds. Qwen3.8 with Terminus-2 at seed 23932 produced a third behavior. When any residue is missing, its code replaces the entire inferred pattern with `[1, 2, 4]`, discarding even a color supplied by the input. Its final confirmation omitted that fallback. The upstream oracle and both pilot Workers produced period three with zero fill.
