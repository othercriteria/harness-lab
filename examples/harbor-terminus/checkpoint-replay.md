# What survives a Worker checkpoint?

A reset can lose a useful observation in two ways. Worker might have too little context left to write a note. Or it might save a good note once, then leave out that observation the next time. The [renderer and Core War runs](renderer-corewars.md) showed both.

We replayed four archived Terminal-Bench 2.1 decisions on local models. These were development probes. We generated new replies from saved public inputs, inspected proposed calls and ran none of them. The [receipt](../../results/worker-checkpoint-replay-496.json) records both freezes, source requests, profile identities, seeds, token counts and observed choices. The original trials and scores stand.

## Give the old note an address

At renderer reset five the previous note was still in a 66-message archive. We compared Glimmer's first proposed Bash command at that boundary. The first three seeds exposed a problem with simply appending the address. Worker still had an instruction to read the manifest. We then changed the retrieval directions, reused those three controls and added three more paired seeds.

| Notice | Prompt tokens | Named the old note | Named the manifest |
| --- | ---: | ---: | ---: |
| Original | 4,646 | 0 of 6 | 6 of 6 |
| Appended address, original retrieval directions | 4,689 | 2 of 3 | 3 of 3 |
| Direct address, index optional | 4,698 | 6 of 6 | 0 of 6 |

The [new fallback](https://github.com/othercriteria/harness-lab/issues/496) gives Worker the direct address, reset number and count of subsequent tool results. The original notice includes old budgets and state. Worker is warned to treat it as stale, unverified memory. Current facts and allowances stay visible. No old note counts as a new summary. Successful resets and fallbacks with no saved note retain their existing instructions.

We checked the message identity and contents in all 13 eligible fallback archives found among completed Harbor Worker trials in the local registry. Eight followed a low-headroom skip. Two needed to reach past another fallback. This audit spans several harness versions and context sizes.

Finding a file is only the first step. Two of the six direct commands requested just 3,000 bytes of the 7,249-byte notice, cutting into the note before the evidence section. Two also listed the history directory. The probes establish a change in where Worker looked. They cannot establish fewer total reads, faster progress or task success.

## Would an earlier reset have helped?

At the request before the renderer skip, Worker had 9,354 tokens of headroom. The next tool cycle left 1,473. The ordinary trigger was 8,192 and the minimum to ask for a note was 2,560. We inserted the existing checkpoint request at the earlier boundary. All three notes validated, costing 617 to 968 generated tokens each. None could include the result of the displaced action.

We also inspected 278 applied resets from 89 historical Worker trials with a 32K context and the same trigger. Twelve skipped the note for lack of space. For each window we searched earlier recorded request headrooms above 8,192 and at or below each alternative threshold, excluding the immediate post-reset request.

| Headroom trigger | Windows with an earlier opportunity | Of the 12 skips |
| ---: | ---: | ---: |
| 9,216 | 137 | 2 |
| 10,240 | 200 | 5 |
| 11,264 | 237 | 8 |
| 12,288 | 251 | 8 |

These counts describe recorded prefixes. An earlier reset can change every subsequent action, including how soon Worker uses its last reset. Even the largest threshold misses four skips. Keep the current trigger while [testing more selective timing](https://github.com/othercriteria/harness-lab/issues/499).

## Ask for more detail or a different structure?

We used two seeds at each of three checkpoints. Glimmer played Core War and worked on an R sampler. Inkling tuned a MuJoCo model. The control used the saved request. One variant raised the suggested maximum from 250 to 400 words. Another invited Worker to distinguish tried and untried options and name an observation that would help choose, explicitly allowing refinement. The last offered the same prompt plus up to three optional rows with an option, status (tried, untried or uncertain) and basis.

All 24 notes validated on the first attempt. We held the reply limit at 2,048 tokens and the note at 4,096 UTF-8 bytes, sharing that space with any rows. We inserted each note and its selected evidence into the saved continuation with the original counters. Each nonstreaming probe allowed one next response of up to 3,072 tokens. This fixes the displayed budget even when note costs differ. The table sums six cases per treatment, including cases where Worker ignored the new field.

| Treatment | Checkpoint tokens generated | First resumed prompt tokens |
| --- | ---: | ---: |
| Existing | 4,380 | 36,231 |
| 400 words | 4,997 | 37,346 |
| Optional distinction in prose | 4,048 | 36,225 |
| Optional rows | 4,701 | 36,762 |

- **MuJoCo.** In the historical run the PGS solver disappeared. Six of eight new notes named it in an inventory, including both controls. None selected it for the next experiment. All eight first proposals inspected files. Retaining the name and acting on it are separate outcomes.
- **Core War.** The first note recorded the Aeka and FlashPaper scores from observation `o0003`. The second dropped those scores. By the fourth checkpoint, the input still named the programs but lacked the scores. Both optional lists called the tests untried, even with an uncertain status available. An ordinary control made the same mistake in prose. The lists made the mistake easier to detect. They could not reconstruct absent evidence.
- **Sampler.** All eight notes kept the existing implementation, the pending test and the sample file. Neither structured reply used any rows. Only the two Core War replies used the field in the entire six-case arm.

Across the historical windows, 240 notes survived including repairs. The median was 236 whitespace-separated words. Of those notes, 114 exceeded the suggested 250 words and only four reached 3,800 bytes. Of 21 initial responses stopped for length, 18 contained only reasoning. Twelve of the 21 came from one DaisyRose profile. More space for the note would address a different constraint.

Keep the current summary instructions and schema. [Test carrying evidence forward](https://github.com/othercriteria/harness-lab/issues/366) from the point where the measurement is still visible. Measure time to the first informative check in isolation, including cases where repeating a test is justified. [Account for note size and accompanying evidence separately](https://github.com/othercriteria/harness-lab/issues/500).
