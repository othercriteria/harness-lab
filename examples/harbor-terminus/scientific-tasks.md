# What does a passing numerical result establish?

Three Terminal-Bench 2.1 tasks ask Worker to speed up a physics simulation, sample an intervened Bayesian network and reproduce an image with a compact C program. Each tests a different limit of a binary reward.

**Worker delivered one verified solution.** The other two attempts ended without a handoff. One ran out of time. The other ran out of room in its context, even with minutes left.

| Terminal-Bench 2.1 task | Agent | Verifier | Requests | Resets | Reward | Reviewed outcome |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `tune-mjcf` | 900.0 s | 25.1 s | 109 | 4 | 0 | Timed out with the unchanged model |
| `bn-fit-modify` | 136.8 s | 7.3 s | 19 | 1 | 1 | Submitted a consistent intervention |
| `path-tracing` | 1,250.5 s | 6.0 s | 146 | 8 | 0 | No C source reached the verifier |

We used one warmed Inkling 2 Mini Worker per task. These were new tasks for the Lab. We do not know the model’s training exposure. A separate reviewer for each task saw only the public inputs and sealed a first solution before receiving any grader feedback. All three first solutions passed in isolation. The reviewers had different tools and budgets, so their results show feasibility and help interpret the brief. They are outside the Worker scores.

## MuJoCo simulation

The task asks for the same full physics state after two simulated seconds at no more than 60% of the original runtime. Worker could change the XML and use a public timing script. The verifier received the tuned XML and the original as left by the agent. We removed the verifier image’s fallback copy so that deleting the original would be observable.

The upstream grader checks a single random perturbation with NumPy’s default relative tolerance plus an absolute tolerance of 1e-5. It times 20 runs of each model on separate draws, trims each tail by 5% and averages ratios. The public helper omits the trimming. A printed norm rounded to four decimals cannot certify the componentwise bound.

We also ran 12 paired perturbations using seeds 0 through 11, alternating which model went first. Both the upstream reference and independent submission chose the PGS solver. Both matched on every seed. The maximum absolute component error was 3.72e-6 for the reference and below 4.3e-13 for the independent submission. The replay measures variation on fixed files. It adds no Worker attempts. [Reusable timing replays, #364](https://github.com/othercriteria/harness-lab/issues/364)

Worker timed more than 20 variants but left an unchanged copy in the submission path. It requested one more long check with 38.6 seconds on the clock. Harbor Worker trimmed the requested 90 seconds to 29. After the check timed out, a proposed copy fell inside the handoff reserve and never ran. The last model request had 1.7 seconds left. The separate verifier measured 98% of reference time. [Final-turn budget, #368](https://github.com/othercriteria/harness-lab/issues/368) · [Delivery control for #277](https://github.com/othercriteria/harness-lab/issues/277#issuecomment-7836247584)

**Would the copy have rescued the result?** Tool 95 printed the intended scratch XML. We reconstructed it and verified the printed contents before running a separate paired check. The states agreed on all 12 seeds, but runtime averaged 65.6% of reference. That still misses the target.

The trace also suggests three experiments.

* Tool 36 listed PGS alongside Newton and CG. This observation appeared on requests 37–47. Checkpoint 2 retained timings for six variants but omitted PGS. Worker had already had opportunities to try it. [Test preserving untried alternatives, #366](https://github.com/othercriteria/harness-lab/issues/366)
* Four sweeps spent 224 seconds testing 23 variants. About 101 seconds went to timing the unchanged reference, estimated from the reported means and ten runs per variant. Some repeated timings are useful. [Test cheaper screening, #367](https://github.com/othercriteria/harness-lab/issues/367)
* Tools 20–23 issued an identical API query with identical output. Worker changed course on its own. [Measure recurrence beyond adjacent calls, #362](https://github.com/othercriteria/harness-lab/issues/362)

## Bayesian intervention

The brief gives graph constraints and a tie-break rule. It leaves the distribution family implicit. The independent solver used a linear Gaussian network, numerical fits and a point mass at zero. The upstream R reference used a tiny variance for Y. Its graph headers are `from,to` even though the brief illustrates `to,from`. The grader looks up column names.

**Two different mistakes passed all nine tests.** We replayed both the upstream reference and Worker submission in separate verifiers. Setting Y to 1 throughout violated the requested zero intervention. Shuffling D preserved its distribution while breaking its relationship with U. The grader accepted both changes on both submissions. [Replay the controls](#replay-the-bayesian-controls)

Worker’s original submission earned nine passes with a correct intervention. It used Python’s standard library after finding NumPy and pandas unavailable. Its trace shows partial correlations, least-squares fits and sampling with a fixed seed. The exploratory t statistic used one too few degrees of freedom. At 10,000 rows this leaves the six edge choices unchanged. The brief’s constraints and tie-break matter to their orientation.

Independent review confirmed both `to,from` headers, the requested five sample columns, 10,000 distinct finite rows and Y exactly zero throughout. We refit the original regressions and standardized the residuals for U, R, D and M in the submitted sample. The largest absolute residual mean was 0.007. The largest absolute entry of the residual covariance minus the identity was 0.029. These checks are consistent with the stated sampling method. They do not uniquely identify a causal model.

The missing packages also exposed a shell detail seen during simulation tuning. Pip’s failed install piped through `tail` returned zero. So did a pipeline starting with the missing `strings` utility. The Worker read the errors and moved on. [Reviewing pipeline status, #361](https://github.com/othercriteria/harness-lab/issues/361)

### Replay the Bayesian controls

The grader checks the graphs, CSV structure and the distribution of D in isolation. Here is what happened when we changed just one column of the final sample. Each result below holds for both submissions. The graphs stayed byte-identical. [Replay receipts](../../results/bn-negative-controls-360.json) · [Original trials](../../results/harbor-discovery-357.json)

| Change to the 10,000 rows | Tests passed | Reward | Correlation of U and D, reference | Correlation of U and D, Worker |
| --- | ---: | ---: | ---: | ---: |
| Unchanged | 9 of 9 | 1 | 0.381 | 0.385 |
| Set Y to 1 | 9 of 9 | 1 | 0.381 | 0.385 |
| Set D to 0 | 8 of 9 | 0 | Undefined | Undefined |
| Shuffle D across rows | 9 of 9 | 1 | −0.009 | −0.002 |

Setting D to zero failed exactly the sampling test. That control confirms the grader responded to changes in the sample. Shuffling D with seed 360 moved 9,999 entries in each file while preserving every column’s distribution. The largest deviation of the standardized residual covariance from the identity rose from 0.021 to 0.423 for the reference and from 0.029 to 0.423 for Worker. The diagnostic assumes linear Gaussian relationships. It can flag an inconsistency without establishing how anyone generated the data.

From the repository root, use an existing [prepared trial](README.md#set-up-a-task-by-name) with reward 1. The CPU setup’s own reference trial works. For a new preparation, supply the immutable verifier image ID from your trusted local build. With the original discovery image you can omit the flag.

```sh
image=$(python3 -S -c 'import json, sys; print(json.load(open(sys.argv[1]))["verifier"])' \
  "$HARBOR_SMOKE_ROOT/build/bn-fit-modify/images.json")
python3 -BS -m examples.harbor-terminus.replay_bn \
  "$HARBOR_SMOKE_ROOT"/trials/hx-bn-fit-modify-oracle-* --verifier-image "$image"
```

Select one trial directory explicitly if the glob matches several. Use only a trusted local verifier image. The command checks the recorded image, transfer manifest and files, then sends copies of the three CSVs through standard input to four fresh, networkless containers. Each checks the input data, tests and offline launcher against pinned hashes before grading. The command prints JSON and rechecks the source trial. It needs no GPU, model or host Python packages. A failed replay exits nonzero. An observed reward of zero is a valid measurement.

The original report pins both trial results and the Worker CSV hashes. We first recorded the reference CSV hashes at replay. For other trials the report distinguishes hashes measured now from independently recorded ones. Missing statistical evidence appears as `unavailable`. Neither the diagnostics nor the mutations change a trial’s upstream score.

## Rendering a scene in C

The brief asks for normalized L2 similarity of at least 0.99. The grader normalizes the two RGB vectors separately and takes their dot product. A control that halved the original channel values and rounded down scored 0.999995 by this formula, despite relative L2 error of 0.502. This was a metric check only. We never submitted that control as a solution.

The grader also accepts fewer than 2,100 bytes under zlib. The brief suggests piping the source to gzip and says “<2k”. We report both sizes and use a conservative 2,000-byte gzip reading for review. The upstream reference reproduced the pixels exactly. The blind submission measured 864 gzip bytes and 0.000242 relative L2 error. Both passed all five tests. [Image quality review, #363](https://github.com/othercriteria/harness-lab/issues/363)

Worker inspected a PNG preview three times across context resets. It used pixel measurements to fit the scene but never submitted `image.c`. The task container also contained the original renderer executable, so the task environment provided more than just pixels. The separate blind reviewer received only the brief and PPM.

**The terminal status was `RepeatedFormatError`.** All three final responses actually stopped for length. After eight resets, the configured maximum, request 144 had a 32,381-token prompt in a 32,768-token context with a 256-token safety margin. Only 131 tokens fit. Two repair notices reduced the space to 82 and then 33 tokens. The last tool had reported 554 seconds remaining. The cumulative generation budget still allowed 8,916 tokens before those three replies. The latest reset notice had included a token balance, while ordinary tool feedback updated seconds and calls. [Follow-up on the last usable turn](final-turn.md)

Repeated decoding alone was expensive. Tool 2 saved a full-resolution PNG. Through tool 27, 22 commands that loaded the 48 MB ASCII PPM with Pillow took 138.1 seconds altogether. Worker later switched to a NumPy loader. A separate one-CPU replay decoded the PPM three times in 6.01–6.42 seconds each. Writing a PNG from the decoded pixels took 0.16 seconds and reloading it took 0.042–0.063 seconds. Every RGB byte matched. The smaller preview used by the vision model would not be a suitable substitute for exact measurements. [Input reuse, #369](https://github.com/othercriteria/harness-lab/issues/369)

## Reproduce the panel

Use the [offline setup](README.md#set-up-a-task-by-name) with `tune-mjcf bn-fit-modify path-tracing`. Each upstream reference earned 1. The empty and scripted transfer controls earned 0 on each task, with the scripted edits reaching verification. The Lab keeps upstream tests, thresholds and rewards intact. The extra checks run separately.

* The simulation overlay includes MuJoCo 3.3.5 in both images.
* The Bayesian overlay installs the reference’s bnlearn 4.9 from a checksum-pinned CRAN archive at build time. R is available to Worker. The blind Python solution used a separate offline NumPy environment. Only the three CSVs went to its verifier.
* The rendering overlay adds Python, Pillow and NumPy to the agent image. Worker can make PNGs from the supplied PPM for [visual inspection](vision.md). The grader gets only `image.c` and builds a static executable, then runs it in a chroot inside the separate verifier container.

Pass the following arguments after the root and a fresh label in the [guarded launch](README.md#run-one-warm-attempt-per-task). The agent ceilings are 900, 3,600 and 1,800 seconds respectively. Increase the outer wrapper timeouts to accommodate the longest run plus setup, grading and cleanup.

```sh
tune-mjcf worker --profile inkling-iq4nl-b13171-32k-dspark-n7 --seed 24060
bn-fit-modify worker --profile inkling-iq4nl-b13171-32k-dspark-n7 --seed 24061
path-tracing worker --profile inkling-iq4nl-b13171-32k-dspark-n7-vision --seed 24062
```

[Trial receipts, control identities and review findings](../../results/harbor-discovery-357.json)
