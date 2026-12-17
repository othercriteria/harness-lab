# What changes the next action on a stalled task?

**Keep the current defaults.** Switching effort sometimes bought a tool call or a usable note. A reminder sometimes changed the next action. We found no verified task improvement.

The [first circuit panel](circuit-fibsqrt.md) showed two problems that look similar in a dashboard. DaisyRose repeatedly lost its place because it could not finish a checkpoint. Three-pass Inkling kept taking actions, but found new ways to ask questions it had already answered. We tried changing how Worker generates a checkpoint and what Worker sees after repeated work. The [receipt](../../results/worker-decision-probes.json) separates the proposed actions, isolated checks and full trial.

## Changing effort

We used the model's own archived messages, tool schemas, seed and sampler fields. Each arm first evaluated the preceding request from scratch with one throwaway completion token. Both then got the same reply limit on the saved decision. We counted the rendered token prefix in common, actual cache hits, tokens processed, prefill and decode time, and whether Worker could parse the action. A server saying `tool_calls` was insufficient. A parsed proposal can still fail at execution.

The first 11 pairs tried native low effort against medium. On DaisyRose, low effort changed the prompt after only three shared tokens. Twice the server reused more tokens than the preceding prime could explain. A resident server can restore an older matching prompt, even after a zero-hit prime. We kept those rows flagged and repeated the key probes with the server's saved-prompt cache disabled (`--cache-ram 0`). Each retained slot could still reuse the immediately preceding request. We rejected timings with any prime hits or continuation hits beyond that shared prefix.

The eight follow-up pairs changed Inkling from medium to low effort and switched DaisyRose from medium to answering directly with `enable_thinking=false`. Each cell gives **ordinary → switched**. Times exclude the identical priming procedure.

| Decision | Reused prompt tokens | Generated tokens | Seconds | Usable next action |
| --- | ---: | ---: | ---: | --- |
| Stock Inkling, short circuit read | 4,443 → 3,931 | 41 → 41 | 0.7 → 0.9 | Both read the simulator |
| Stock Inkling, portfolio checkpoint | 24,006 → 0 | 662 → 557 | 8.6 → 14.9 | Both notes parsed |
| Stock Inkling, circuit length retry | 8,611 → 0 | 4,096 → 76 | 38.5 → 3.2 | Only low proposed compiling the simulator |
| DaisyRose, circuit checkpoint | 4,033 → 4,033 | 2,048 → 1,655 | 30.3 → 24.4 | Neither. Direct emitted 4,329 bytes of summary |
| DaisyRose, circuit checkpoint repair | 10,970 → 10,970 | 2,048 → 774 | 25.8 → 10.1 | Only direct returned a valid note |
| DaisyRose, Scheme checkpoint | 3,683 → 3,683 | 2,048 → 2,048 | 31.5 → 35.9 | Neither |
| DaisyRose, portfolio checkpoint | 3,683 → 3,683 | 949 → 668 | 15.4 → 12.4 | Both valid |
| DaisyRose, distribution checkpoint | 3,683 → 3,683 | 781 → 495 | 11.0 → 7.9 | Both valid |

**The largest apparent saving did not replicate consistently.** The exact same low-effort Inkling request, including its seed, had exhausted 4,096 tokens in the first series. The later compile command addressed the missing executable, although its pipeline could print success after a compiler failure. On the portfolio checkpoint, prefill alone rose from 2.0 to 9.6 seconds. We kept Inkling effort fixed.

DaisyRose’s direct repair preserved the observed input bit order, the sample calculations and the fact that no implementation existed. It suggested fast doubling and called the design feasible before counting the gates. A valid note can preserve an untested assumption. We chose to switch only an already-offered repair, leaving the first checkpoint and all ordinary work alone.

These are one-response diagnostics. Blocking generation bypasses online loop interruption. The initial length-retry probes allowed 4,096 tokens for ordinary actions, less than the original long replies. Swift ran out on both settings on two Scheme histories, including one where the original, longer attempt had recovered. Stock Inkling's low-effort Scheme checkpoint produced a tool call that exceeded the 4,096-byte summary limit. The original caps, full attempts and sampled decisions answer different questions.

### What happened in the full circuit attempt?

We repeated the original DaisyRose run with seed 24025, 32K context, 131,072 generated tokens, 256 requests, 256 tool calls and the same separate verifier. We checked both image IDs, all task files and the original controls. Only a checkpoint repair would disable thinking. The ordinary repair eligibility test still applied, including measuring headroom with the template the repair would actually use. No extra call or budget was granted.

**The switch never fired.** The first request was byte-identical to the original. The second already differed. Requests 4 through 6 exhausted 23,906, 24,015 and 23,958 tokens on reasoning alone. Each failure left little in the next prompt to trigger a checkpoint. Worker stopped on the existing format retry limit after 953.3 agent seconds with no handoff. The verifier took 6.3 seconds and awarded zero. The unchanged starter still passed only 2 of the 25 supplemental cases.

The original attempt reached seven resets. The new one reached none. This is a failure of the policy to cover a common stall, with no live evidence about the effect of changing effort at a checkpoint. Reproduce the pilot at [commit `1700984`](https://github.com/othercriteria/harness-lab/tree/1700984) using the [same setup](circuit-fibsqrt.md#reproduction) and adding `--worker-direct-checkpoint-repair` for DaisyRose MTP 2. We retired that experimental switch after the run.

### Could we intervene one turn earlier?

We repeated three ordinary length retries on DaisyRose with the saved-prompt cache disabled. Direct generation got a parsed tool call on all three. The new circuit stall elicited a proposed copy of the simulator in 1,778 tokens. The workspace policy would reject `write_file` at `/tmp/check_semantics.c`. We confirmed that with the actual mutation path check without writing the file. In Scheme, the 119-token response requested the last two archived messages, including a repair notice. Medium effort ran out at 4,096 tokens on both histories.

For a control where DaisyRose had originally recovered after 6,518 tokens, we allowed both arms 8,192 tokens. Medium proposed reading older messages after 6,962 tokens and 92.6 seconds. Direct proposed listing files after 48 tokens and 2.9 seconds. Neither proposed an implementation step.

The most promising change in these three pairs was getting to a tool sooner. We required a usable action at the new circuit stall before running another full attempt. An ineligible file operation fell short. We found the same mismatch in [nine earlier Harbor attempts](https://github.com/othercriteria/harness-lab/issues/325). A larger reply or context allowance would be easier to justify if the Worker had started building or testing a circuit.

## Asking for a reusable helper

We looked for [shared multiline Bash blocks](repeated-actions.md) in 181 completed Harbor Worker attempts with distinct Harbor IDs. Of 98 with reward, 16 crossed the threshold. Of 83 without reward, 18 did. One circuit attempt accounts for 3,240 of the 3,638 known seconds in later matching commands across those 34 traces. One duration is unknown. Those commands include useful work too.

The reminder named an earlier observation, suggested saving a parameterized helper if still needed and encouraged moving on if the answer was known. We picked the histories by hand. The G-code trace had already crossed the byte threshold. Raman and the first circuit example had repeated code but had not crossed it yet.

| Decision | Ordinary next action | With the reminder |
| --- | --- | --- |
| G-code rendering | Saved a script, 705 tokens | Saved a reusable function, 756 tokens |
| Raman data | Reparsed data, 422 tokens | Reparsed data, 494 tokens |
| Circuit sample | Repeated exactly the calculation for index 141, 89 tokens | Saved a fixed script for both known examples, 130 tokens |
| Circuit period | Searched up to one billion, 151 tokens | Searched up to 500 million, 147 tokens |

The G-code proposal with the reminder shared **zero** bytes under the multiline measure, down from 892. Both versions still contained `y0,y1=min(ys)`. We ran each proposal in a disposable offline copy of the original agent image and tried its saved code again from a fresh process with the same scratch directory. All four executions failed unpacking a single float. This tests file reuse across processes. It does not test whether a model remembers to use the file after a context reset.

We also tried the reminder immediately after the threshold on two histories that later earned full reward. On distribution search, ordinary continuation proposed a solver and a numerical check in 312 tokens. The reminder produced a 185-token helper and an `echo ok` without running the calculation. On portfolio optimization, the ordinary response proposed an edit in 1,630 tokens. The reminder ran out at 2,048 tokens partway through a tool call. We did not execute these proposals or assume the edit was correct.

## Checking the measurement before scaling the search

On layout reconstruction, many placements gave exactly the same loss. We asked Worker to check a known positive and a deliberately wrong case before scaling up. Both responses wrote a new matcher and launched a search without that control. The reminder cost 821 additional generated tokens. It also prompted a better treatment of clipping.

We tested the two proposed scoring functions in the isolated task image. We placed a 4 by 4 tile with a transparent left half and a solid red right half on an 8 by 8 background. Each row scores three placements against the same image. Lower is better.

| True horizontal offset | Proposal | Correct | Shifted to 0 | Shifted to 7, only transparent pixels in view |
| --- | --- | ---: | ---: | ---: |
| 2 | Ordinary | 0 | 3,704 | 0 |
| 2 | Reminder | 0 | 3,704 | 0 |
| −2 | Ordinary | 3,704 | 7,408 | 0 |
| −2 | Reminder | 0 | 3,704 | 0 |

A single positive and negative pair could have passed while leaving the worst error untouched. At the other layout boundary, the reminder prompted an edit and score of a proposed placement instead of searching another component. Neither response offered a known answer.

The passing TeX control still inspected the log in both arms. On the passing scheduling history, the ordinary continuation proposed the calendar after finding two viable slots. The reminder instead elicited a new check, which failed in the isolated image before testing any case. It tried to set the hour on a Python `date`. This is a cost of interrupting productive work, even though one bad turn need not spoil the whole task.

## The same search from three angles

At circuit request 87, the previous search had checked every index below 300 million without finding a period. The index the circuit needs cannot exceed 65,535. All three ordinary continuations proposed searching up to a billion. They share one history and seed and count as one comparison point.

* The helper reminder kept the search and reduced its upper bound.
* The measurement reminder switched to inspecting the simulator.
* Asking what range could still change the implementation switched to printing the first 40 residues.

Neither redirect proposed building the circuit. We did not run the long searches again or count their expected cost as time saved. A useful next experiment would measure whether a short sequence of actions produces a new artifact, beyond changing the spelling of the command. The archive and the passing controls give little reason to inject either reminder routinely.

## Scope of the comparisons

For each reminder comparison, we appended a single user message to the treatment request and left the original tools and generation allowance within each pair identical. Each reminder arm and its control got at most 2,048 generated tokens. Older Inkling histories ran on the newer stock DSpark 7 backend in both arms, including histories originally collected at low effort. The circuit reminder probes used three-pass Inkling. The receipt includes original request digests, reminder text, generation order and measured costs. We checked proposals separately after collecting them. No probe output entered a live Worker attempt or changed a benchmark score.
