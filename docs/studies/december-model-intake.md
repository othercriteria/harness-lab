# December Worker model intake

> Study record. Decisions and commands below describe this experiment. See the [working ladder](../ladder.md) for current selections.

This screen asks whether newly available recipes can use the actual Worker tools, produce a correct artifact and support their handoff. It uses the existing 32K codec protocol on one RTX 4090. Each selected task and recipe gets one warm attempt at seed 19560. The codec allows 40 seconds for the agent and 45 seconds overall. Frame Decoder and SQLite use their respective 60- and 600-second protocols. The feasible task requires stateless encoding and decoding of eight independent flags in one byte. A separate replay uses two isolated Python interpreters to check every vector and every byte. Downloads overlapped some trials. [Task contract](../../tasks/contract-codec-b/public/task.md) · [Per-attempt measurements and review](../../results/december-worker-intake.json)

## Visible reasoning and tool history

Qwen3.8 with `enable_thinking=false` completed eight requests without returning a reasoning field. Worker parsed edits, tests and structured finalization, accounted for 1,037 completion tokens, and returned an accepted handoff. Observatory displayed the tool calls and usage on the completed request cards. The streaming regression covers absent, null and empty reasoning fields. The live ladder calls used ordinary completion responses. Internal compute cannot be inferred from an empty transport field.

With the xhigh recipe, Qwen produced correct code but reached the 40-second agent deadline before submitting. On its second request the client sent back the first response's 3,463 characters of reasoning. The server rendered them after two tool results, even with `preserve_thinking=false`. In a separate template replay with an additional user turn, the default and false settings dropped a marker in the prior reasoning, while true kept it. All three retained the tool result. The phase boundary matters when estimating how much context a template reclaims. [Qwen model card](https://huggingface.co/Qwen/Qwen3.8-27B) · [Template receipts](../../results/december-worker-intake.json)

## Qwen4 on 24 GiB

Both codec dispositions passed outer review. On the feasible variant Qwen4 edited the stubs and ran the five supplied tests. On the infeasible variant it tried a ninth bit, reproduced the overflow, restored the starter and gave the pigeonhole proof. SQLite took 70.8 seconds. The 13 public tests passed, but the supplemental verifier passed only 32 of 33 checks. The planner's case-sensitive lookup treated an existing `SCHEMA_MIGRATIONS` table as missing and proposed applying version 1 twice. This task remains an open qualification gate. [Qwen4 investigation](https://github.com/othercriteria/harness-lab/issues/264)

The runtime reported 42 of 42 layers offloaded. The dedicated token-embedding table used an additional 10,987 MiB CPU mapping. The explicit tensor override prevented automatic fitting from adjusting placements, so the configured 1,536 MiB reserve was not a guarantee. Minimum sampled free VRAM was 1,075 MiB during the feasible codec and 1,140 MiB during the blocker. The first load took 51.8 seconds and the next took 6.0 seconds under different filesystem-cache conditions.

| Feasible codec, low effort | Output tokens | Decode tokens/s | Agent and canonical check | Including independent replay |
| --- | ---: | ---: | ---: | ---: |
| No draft | 835 | 122.5 | 10.8 s | 12.5 s |
| Embedded MTP, at most two draft tokens | 831 | 182.8 | 8.5 s | 10.4 s |

Both initial rendered prompts had the same digest. The sampled trajectories diverged on their first replies. The pinned file's embedded prediction head accepted 504 of 650 draft tokens. This test used the head in those exact GGUF bytes; its lineage relative to separately published heads was unverified. At shutdown the server reported 418 MiB of free device memory in the draft run. During the unassisted codec runs, one-second GPU-busy samples wholly inside returned requests ranged from 64% to 89%. These samples combine prefill and decode. The operator observed a stable desktop and accepted this exact `qwen4-35b-iq4xs-32k-low-mtp2` profile for monitored use on skaia. The exception covers its pinned weights, b13171 backend, 32K context and draft depth two. Other recipes retain their usual headroom policy. The existing exclusive GPU session, memory-pressure guards and service restoration apply. [Independent 4090 measurements](https://github.com/adeism/qwen4-35b-a3b-rtx4090-audit)

The monitored SQLite repeat used the same seed and the approved two-token profile. Decode rose from 130.8 to 177.2 tokens/s and ready-model time fell from 70.8 to 58.8 seconds even as output grew from 7,358 to 7,802 tokens. Both submissions failed the same ledger-case check. The minimum free VRAM across 62 one-second samples in the ready-server window was 354 MiB. Median GPU busy time within sampled model requests was 72.5% with MTP versus 82% in the shorter sample of the unassisted run. In this case, higher measured throughput came with lower sampled utilization.

## Stock and Swift Inkling

Both submitted correct codecs. Swift used two responses and 590 completion tokens. It implemented the codec and ran the supplied exhaustive tests in one shell call, then cited them in its handoff. Stock Inkling added five regression tests and used four responses and 1,484 tokens. Their decode rates were 141 and 136 tokens/s. Most of the observed time difference came from the amount of work generated. [Swift qualification](https://github.com/othercriteria/harness-lab/issues/265)

On llama.cpp b13171, both stock-target draft configurations passed. DSpark accepted 844 of 1,102 proposed tokens and decoded at 137.3 tokens/s. DFlash2 accepted 863 of 1,196 and decoded at 136.7 tokens/s. Both used a draft length of two. These are different sampled trajectories. The subsequent [fixed-prefix replay and sampled Worker comparison](draft-decoding-267.md) measures the two drafters at depths two, four and seven. [DFlash2 investigation](https://github.com/othercriteria/harness-lab/issues/267)

## DaisyRose

The follow-up gives DaisyRose and the deployed base Qwen recipe the same five-task queue, with three independently reviewed successes required on each task. It includes repeated seeds on SQLite and the two-release Git backport. [Combined Worker qualification](daisyrose-qualification.md)

DaisyRose Q4_K_XL placed 66 of 66 layers on the GPU without a drafter. It decoded at 44.8 tokens/s, generated 1,364 tokens and added three regressions. The codec and handoff passed in 37.8 seconds including the external replay. The operator saw near-saturated GPU utilization on the desktop; this cell did not record a utilization series. [DaisyRose qualification](https://github.com/othercriteria/harness-lab/issues/266)

## Harder ladder trials

On SQLite at seed 19560, Swift-Inkling took 61.8 seconds and DaisyRose took 554.0 seconds under the same 600-second protocol as Qwen4. Both finished cleanly, passed all 35 canonical tests, and passed 32 of 33 supplemental checks. All four recipes (Swift, DaisyRose and the two Qwen4 configurations) used a case-sensitive comparison against the spelling stored in the SQLite catalog. Each proposed reapplying a migration that was already on record. DaisyRose spent much of its additional time testing, including genuine CLI rollback and invalid-history cases. Those tests missed the defect. [Graded local trials](../../results/december-ladder-followup.json)

The public brief requires a read-only plan that preserves the history of an existing ledger. SQLite resolves the ASCII identifiers `SCHEMA_MIGRATIONS` and `schema_migrations` to the same table. A query comparing `sqlite_schema.name` as ordinary text can distinguish those spellings. The public examples use lowercase. Three fresh hosted agents independently implemented the full public assignment without a casing hint. GPT-6.2-Sol at low and high effort and GPT-6.2-Astra at high effort each explicitly selected `COLLATE NOCASE`. All three first submissions passed 35 canonical and 33 supplemental checks in the isolated evaluator. This supports retaining the unhinted fixture as a test of SQLite semantics. The related hosted agents had different tools and budgets from Worker, so the results do not estimate relative model reliability. [Task contract](../../tasks/sqlite-migrations-core-guided-v8/public/task.md) · [SQLite name resolution](https://sqlite.org/lang_naming.html) · [Blind controls and grading receipts](../../results/december-sqlite-blind-control.json)

Stock medium-effort Inkling also ran Tabreport on the two seeds that selected RANA. Its artifacts passed all checks, including the separate bare-carriage-return CSV replay. The first handoff attributed both JSON and CSV smoke tests to a post-edit command that ran only JSON. The previous command had exercised both formats. The second handoff accurately identified what its 33 passing tests covered. Across this pair and the earlier three-seed screen, Inkling has five accepted artifacts and two accepted handoffs. RANA retains the provisional selection with two full results on its 300-second protocol. Inkling's 240-second protocol leaves ample time in these attempts. [Selection history](../ladder.md) · [Matched-seed results](../../results/december-ladder-followup.json)

## Variable loop depth

Stock Inkling uses three passes through its middle blocks. The separate research checkpoint shares weights across a configurable number of passes, trained mostly at three and exposed to one through five. Going from three to five increases layer applications per token from 48 to 72. The publisher found its largest gains past three passes on tasks involving serial lookup. The GGUF backend documents one through six passes. [Publisher experiments](https://thinkingmachines.ai/news/inkling-2-mini/) · [GGUF settings](https://huggingface.co/ggml-org/TML-d24-varloop-research-GGUF)

The three-, five- and six-pass Worker profiles use the same IQ4_NL bytes, no draft model, low template effort and a server reasoning budget of zero. Changing the pass count requires a model reload. The observable quantities are effective loaded depth, generated reasoning fields, actions, checked results and elapsed time.

| Task | Passes | Effective layer applications per token | Completed output tokens | Decode tokens/s | Time to verified result |
| --- | ---: | ---: | ---: | ---: | ---: |
| Feasible codec | 3 | 48 | 411 | 102.5 | 10.5 s |
| Feasible codec | 5 | 72 | 1,086 | 70.7 | 24.5 s |
| Frame Decoder | 3 | 48 | 1,106 | 107.6 | 15.1 s |
| Frame Decoder | 6 | 84 | 922 | 61.4 | 20.4 s |

All four submitted correct artifacts and supported their handoffs with observed tests. Every completed response omitted `reasoning_content`. The codec implementations even chose different valid bit orders. The three-pass version left the original stubs in the file, shadowed by its working definitions. Both Frame implementations appended new regression cases after the original cases and passed all 16 canonical checks. Frame used its separate 60-second protocol. An initial Frame launch selected the wrong split and stopped before inference, recorded separately. Six passes are outside the training range. The extra compute bought fewer output tokens on Frame and still took longer. At the observed Frame decode rates, the six-pass model would have to generate about 57% as many tokens to break even on decode time alone. It generated 83%. A depth advantage in correctness remains open.

### Can Swift and variable depth be combined?

Swift's published text configuration sets `is_varloop` to false. The research checkpoint sets it to true. The checkpoints share early training and diverge later. Swift's publisher describes penalizing tokens associated with pathological overthinking, followed by contextual on-policy distillation. [Swift configuration](https://huggingface.co/ukisai/Swift-Inkling-2-Mini/blob/main/config.json) · [Research configuration](https://huggingface.co/thinkingmachines/TML-d24-varloop-research/blob/main/config.json) · [Swift training](https://huggingface.co/ukisai/Swift-Inkling-2-Mini)

The cheapest proxy is to sweep a **small nonzero visible reasoning budget** at fixed depth, then compare depths at that budget. Swift's potential advantage is choosing which work to skip, something a hard cap cannot teach. If the recipes win on different kinds of work, select between them before dispatch and count model load plus prefix warmup on switches. A research alternative would distill verified Swift trajectories into the variable-depth student and retest each depth on untouched tasks. That approach needs training and a fresh qualification campaign. These runs establish the inference controls only.

## JavaScript, Git and Terminal-Bench 2.1

The ladder used seed 23201 and Harbor used seed 19550. On Harbor we crossed the two assignments after both initial artifacts passed. Each ladder recipe ran the existing 30-second JavaScript release-selection and 60-second single-branch Git backport protocols once per task. The times below start with a warm server and include the independent ladder checks. All six submitted correct artifacts and supported their handoffs. On Git the grader checked the submitted branch, commit ancestry, preserved refs, tests and behavior. [Per-attempt evidence](../../results/december-worker-breadth.json)

| Worker recipe | JavaScript | Git backport |
| --- | ---: | ---: |
| Swift-Inkling, medium effort | 6.9 s | 14.8 s |
| Qwen4, low effort with two draft tokens | 8.4 s | 11.5 s |
| Variable-loop Inkling, three passes and zero reasoning budget | 8.0 s | 16.9 s |

The variable-loop model emitted no visible reasoning in either run. The reigning stock Inkling recipe has three accepted runs at each ceiling. Its JavaScript run at the same seed took 7.7 seconds. Its Git runs used different seeds and took 20.2–25.5 seconds. Even the smallest observed model loads in the new panel took 6.4 seconds, so switching models for a short job can cost more than the observed difference between warm recipes. [Historical ladder results](../ladder.md)

On Harbor, Qwen4 completed the induction proof in `prove-plus-comm` in **5.6 agent seconds**, using 624 completion tokens across four responses. Swift used 7,450 tokens across thirteen responses and took **60.8 seconds**. Both completed the supplied induction and invoked `coqc`. A separate audit checked the theorem type, kernel and assumptions for each submitted object and for a fresh build of each source. Historical stock Inkling runs at seed 21841 also passed at low, medium and high effort in 46.5, 69.8 and 77.2 agent seconds respectively. One attempt at each setting gives limited evidence about relative speed. [Historical effort panel](../../results/harbor-inkling-effort-breadth.json)

On `polyglot-rust-c`, Qwen4 submitted source in **223.6 agent seconds** and earned upstream reward 1. Independent fresh Rust and C++ compilations both passed the eight bounded inputs through `N=42`. Both also passed 46 and 47, then failed the additional precision cases at 92, 93, 94 and 100. The handoff disclosed the limited integer range but claimed g++ 13.2.0 despite the version probe reporting 13.3.0. The earlier Flash-Next run took **728.7 seconds** and passed every additional precision case. It used the same task checksum, image IDs and 900-second ceiling and a different seed (21841). Qwen4 was faster in these samples; Flash-Next delivered a wider numerical range. [Flash-Next comparison](../../results/harbor-flash-next-cpu39-172.json) · [December cells](../../results/december-worker-breadth.json)

Swift reached the 900-second polyglot ceiling without exporting a source file. Its only completed tool call inspected the compilers. Four completed responses ran out of output tokens, and the final request was still in flight when Harbor stopped the trial. Replaying stock Inkling’s exact-repetition detector on the completed reasoning identified a loop in just one response. It would have detected that loop after 58,516 of 89,001 reasoning bytes. Most of the observed cost falls outside that detector's scope. Both Harbor sessions restored their entry-state services. Qwen4’s minimum sampled free VRAM was 382 MiB on the polyglot and 385 MiB on Coq.

## Qwen4 on the longer ladder tasks

The same 32K, low-effort, two-draft-token Qwen4 recipe ran seven warm trials on three familiar tasks. All seven passed their canonical tests and submitted in time. Three artifacts survived independent behavioral checks and source review. Two also had an accurate handoff. The table includes the separate CSV replay time on Tabreport. The Git task retained its existing 2,048-token per-request thinking cap. [Per-trial results, handoff findings and storage replay](../../results/qwen4-ladder-qualification.json)

| Task | Accepted artifacts | Full results | Ready-model range |
| --- | ---: | ---: | ---: |
| Two-branch Git backport | 0/2 | 0/2 | 71.9–78.3 s |
| Event importer v13 | 1/3 | 1/3 | 49.0–87.4 s |
| Tabreport diff | 2/2 | 1/2 | 32.9–41.6 s |

Both Git attempts delivered two valid commits with passing branch tests. Both legacy branches converted an unrelated error from the diagnostic writer into a usage-error exit. The stable branches handled it correctly. The historical incumbent also missed that behavior on these two seeds under the revised verifier. [Git verifier replay](../../examples/checking-backport-verifier/README.md)

On Event, the first attempt handled transaction failure and resource cleanup, with an accurate handoff at 87.4 seconds. The second passed all 28 canonical tests and all 13 behavioral probes, but caught every SQLite integrity error as a duplicate. In a separate replay a trigger rejected a new id after a provisional insert. Worker reported one duplicate and committed the provisional row. The third made the same mistake and also left an input file open when closing the store raised an interruption. The reference, both blind submissions and the previously accepted RANA submission propagated the original error and rolled back in the replay. Qwen4 earned one full result against the existing two-of-three threshold. [Event comparison and selection rule](event-importer-v13.md)

Both Tabreport implementations round-tripped an embedded carriage return in CSV. The faster handoff claimed 23 added regression tests. Its diff added 17 to the 21 supplied tests. On the same seeds RANA earned two full results in 209.6–258.0 seconds. Qwen4 is a promising choice when artifact turnaround matters, with a substantial timing advantage in this pair. There is still little evidence on its handoff reliability. The lowest sampled free VRAM in the ladder batch was 304 MiB, on Event.

## Qwen4 on the million-row Vim task

Worker submitted a seven-line Vim script with three distinct macros totaling 92 keystrokes. It transformed the million-row input byte-for-byte, and running it again preserved the result. Harbor awarded reward 1 with all five checks passing. Agent time was **564.3 seconds** and verifier time was **85.9 seconds**. The first script already matched the full file 113.9 seconds into the attempt. Worker spent much of the remaining time timing variants and adding idempotency, which the public brief did not require. Tool calls occupied 413.0 seconds of agent time. [Qwen4 timing, artifact identity and review](../../results/qwen4-harbor-vim.json)

Earlier 32K and 64K low-effort Inkling attempts reached the 1,200-second limit. The medium-effort versions succeeded in 970.0 and 1,198.7 agent seconds. All five runs used the same task bytes, images, seed and ceiling. Current Worker can give a shell command up to 120 seconds, up from 60. Qwen4's first successful full-file check took 66.9 seconds on its own. A model-only timing comparison would require rerunning Inkling with the current Worker. [Historical Vim panel](../../results/harbor-vim-worker-recipes.json)

## First maintenance assignments

Each pair of Workers received the same public snapshot, brief, seed and 240-second task ceiling. The Maintainer staged and reviewed all four submissions. The documentation pair addressed the live replay guide. The coding pair wrote regression tests for reasoning after a first-submission review. Task time starts with a ready model. Dispatch time includes job setup through verified cleanup. [Job identities, acceptance decisions and verification results](../../results/december-worker-dogfood.json)

| Assignment | Worker | Task | Dispatch | Review |
| --- | --- | ---: | ---: | --- |
| Quiet-session replay guide | Qwen4, low, MTP2 | 42.3 s | 56.4 s | Landed after editing |
| Same guide | Swift-Inkling, medium | 75.4 s | 99.6 s | Viable alternative |
| Review-phase regression tests | Variable-loop Inkling, three passes | 26.5 s | 50.5 s | Landed after editing |
| Same tests | DaisyRose, medium | 109.1 s | 133.4 s | Viable alternative |

Both documentation patches found the right records and eight service units. The Maintainer made the owner-supplied ID and root mandatory in the example, added the systemd load state and operator procedure link, and rehearsed the commands. The current and already-restored sessions displayed identical live service states while the current session owned the GPU. Their saved records distinguished them. [Live replay guide](../../examples/preparing-worker-package/README.md#replay-on-a-configured-workstation)

Both original test suites passed on the intact module and caught six of seven deliberate regressions in isolated replays. Neither caught thinking being enabled while the production controller was still pending. The brief described an offered review and supplied the phase helper alone. Both Workers used the literal decision `offered`. The controller sets `pending`. The reviewed suite uses the real decision values and detects all seven regressions. Passing the controller's state definitions with the helper would be a cheap change to the next assignment. The variable-loop Worker produced its suite in six responses with no visible reasoning field content. Each recipe has one maintenance sample. [Landed tests](../../tests/test_inference_phase.py)

## Running a recipe

The recipe entries pin target files, optional draft files, backend revision, binary digest, sampling and launch flags. On x86-64 Linux, `nix build .#qwen4-llama-server` realizes the optional b13171 CUDA 12.8 binary used for Qwen4, DFlash2 and the variable-loop profiles. For a new host, check that the binary and weight locations in your chosen registry entry match your installation. The scored ladder selection is separately versioned. [Profiles](../../configs/servers.json) · [Ladder procedure](../ladder.md#choosing-a-recipe-for-your-workstation)
