# Check a small AnTT proof in a disposable VM

The Lab has three original development exercises in [AnTT](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt), the proof language of Rattle. All provide a short guide with a worked doubling example. The first two supply the proof cases. The third leaves the induction to Worker.

- [Reserve space](../../tasks/reservation-proof/public/task.md) asks for a recursive function and a proof that it grants *exactly* as much as fits. A zero grant is safe but often wrong.
- [Batch two requests](../../tasks/reservation-batch/public/task.md) adds a proof that two successive grants have the same total as one combined request. It changes which argument of addition reduces first. Each run starts from scratch.
- [Verify an accumulator loop](../../tasks/reservation-loop/public/task.md) asks Worker to prove that two implementations agree for every pair of inputs. Worker writes the equations of the proof and may introduce up to three helper theorems. The [guide](../../tasks/reservation-loop/public/GUIDE.md) explains how to state a helper without supplying an invariant.

All three use mathematical naturals. The first two fix the reservation wrapper. The third fixes the loop and the equality certificate type. It makes no claim about executable Rust, fixed-width arithmetic, Rattle's compiler or its verified backend. Upstream estimates [four to six hours to bootstrap that compiler](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source). We used the standalone checker to keep qualification cheap.

## Provision once

Use an x86-64 Linux machine with access to KVM. In addition to the [Lab environment](../../docs/operations.md), supply Docker for the build, GNU cpio, util-linux `prlimit`, curl, tar, GNU core utilities, and a seccomp-enabled `qemu-system-x86_64` with the PC machine, KVM and `isa-debug-exit`. The kernel must boot an uncompressed initramfs with built-in serial console support and procfs. The tested host used QEMU 11.1.2 and Linux 6.18.67. Docker access is privileged. Review the pinned inputs and [build script](build.sh) first. Use a new directory on local storage, outside any repository made visible to Worker.

From the checkout root on the reference NixOS workstation, after setting up the development shell and the Lab runtime, run

```sh
build="$LOCAL_HARNESS_ROOT/antt-pilot-v1"
bash examples/antt-guest/build.sh "$build" /run/booted-system/kernel
export LAB_ANTT_GUEST="$build/guest"
.venv/bin/python -m examples.antt-guest.controls "$build/controls"
```

On another system, pass a suitable readable bzImage as the second argument. Keep the three files in `guest/` together. The script checks the source archive digest and pins the Rust container, nightly and Cargo lockfile. The non-root build container downloads dependencies first, then compiles offline with a 16 CPU and 24 GiB limit. A clean rehearsal took about 3 minutes 41 seconds including downloads with the container image cached. The build tree occupied about 1.5 GiB on the test filesystem. The uncompressed initramfs and kernel together were about 100 MiB. Rebuilds can differ bytewise. Trust only images you provisioned and reviewed. The hash file detects drift relative to a captured run and cannot establish provenance by itself.

The control command needs no model. It creates a fresh output directory and prints the task, case, proof verdict, independent behavior verdict and end-to-end seconds. Expect a passing reference, a parenthesized edit, rejection of under- and over-grants, changed premises and missing proofs, rejection of a wrong proof even when the behavior probe passes, and a final passing reference. A refused source has no behavior verdict. The batching task has an extra invalid induction case. The loop controls rename a helper instead of adding parentheses and reject both an incorrect induction step and circular reasoning despite correct arithmetic.

## Compare a local recipe

Use the usual [GPU admission and service precautions](../../docs/operations.md). To repeat one longer-clock development campaign, run

```sh
python scripts/lab.py pilot --tasks reservation-batch --protocol reservation-120-v1 \
  --profile muse-glimmer-15-int4-b13494-32k-medium-dflash7 \
  --warm-current-prefix --seeds 55001 55002 55003 \
  --output "$LOCAL_HARNESS_RUNS/antt-batch-local-001"
```

Use a fresh output name each time. The launcher snapshots the guest digests before dispatch. Each trial validates the kernel and base image, keeps the bytes in memory and records `antt-guest.json`. The model API and credentials stay outside the guest. The public tree contains no build tools or verifier. File edits, reads and ordinary commands use the usual Worker sandbox. Only the precise standalone bash command `antt check` requests a proof check. Shell pipelines, arguments and arbitrary programs cannot invoke the guest runner.

## What a pass means

1. The outer harness enforces file scope and reconstructs the submitted module from the frozen template. The first two tasks admit only bounded expressions in fixed holes. The loop task also admits restricted helper signatures and blocks of named equations. Its loop, certificate constructors and final theorem statement stay fixed. AnTT checks binding, coverage, structural recursion and types. The model cannot add imports, axioms, declarations, flags or cache files.
2. For each check, the host appends one source file to the clean initramfs. QEMU starts a disposable KVM guest with 512 MiB RAM and two vCPUs. It has no disks, shared directories, network adapter or GPU. The host bounds QEMU to 2 GiB of address space, 8 CPU seconds, 10 seconds of wall time and 64 KiB per output file. The host process disables transparent huge pages for its own execution. The guest allows virtual memory overcommit inside its fixed RAM budget to accommodate the checker's large stack reservation.
3. Guest PID 1 runs the checker unprivileged. It uses a small term arena, one checker thread, no holes, no opt-in axioms and no native extensions. After elaboration and the fast kernel, `antt-core` rechecks the freshly produced terms with the proved kernel and prints `pilot.certify`. A separate guest repeats the whole process on the final submission. Neither an earlier successful check nor a matching line in console output is sufficient.
4. A separate networkless Bubblewrap evaluator interprets the three grant expressions as a tiny first-order language. It compares against Python integers for 969 combinations of available space, usage and request, including values near 2^64, plus 5,508 two-request cases. It does not run AnTT or a compiled Rattle executable. Review the receipt, actual diff and cited observations independently of the model's account.

The guest reduces exposure to untrusted checker inputs. It does not prove the checker, guest kernel, VMM or build chain honest. A compromised guest could misreport acceptance. The finite probe checks grant behavior independently and cannot validate the proof. See [upstream's trusted base](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md#trusted-base). This checkout includes original fixtures and build instructions. It does not redistribute upstream sources or the guest image.

## The first two tasks

The [trial receipts](../../results/reservation-proof-550.json) cover a small development comparison on 2026-12-21. We supplied the same public files for a given task, used the same seeds 55001–55003 across recipes and warmed the current prefix. The clock allowed 114 seconds for Worker and 6 seconds for verification. The second task was designed after seeing the first results. A fresh reviewer saw only the public materials for each task, found no blocking ambiguity and independently submitted the same bytes as the reference before seeing any checker output.

These are median ready-model seconds, including final verification, with the median number of generated tokens in parentheses. A median covers all three attempts in that campaign. Model startup is separate.

| Recipe | Single | Batch |
| --- | ---: | ---: |
| Glimmer 1.5, medium, DFlash 2 | 13.5 s (1,351) | 18.3 s (1,980) |
| Swift-Inkling, DSpark 7 | 12.0 s (1,085) | 19.4 s (2,279) |
| Inkling 2 Mini, low | 12.2 s (878) | 21.9 s (2,024) |
| NemoChonk Nano, low, expert cache | 22.0 s (786) | 36.6 s (1,687) |
| DaisyRose-27B, medium, MTP 2 | 35.2 s (2,437) | 102.9 s (8,232) |

All five recipes passed three times on each task in these campaigns. Every successful file matched its task's reference byte for byte. Glimmer and both Inkling recipes passed every first check. Nano and DaisyRose each repaired one rejected attempt per task. The clearest distinction is time to a common answer. This small, heavily scaffolded sample gives little reason to rank general proof ability. Cold start matters for a single job too. Loading Nano took about 100 seconds on its single-task retry, compared with about 6 seconds for Glimmer.

The example shows how to construct an indexed proof by recursion. The starter already supplies the cases and types. A model can exploit that structure even if it has never seen AnTT. The [pinned upstream commit](https://github.com/anthropics/rattle/commit/3237c1496bb7566637d2bacf51c67d8c984d4e56) dates to December 17, 2026. The recorded model repository dates concern GGUF publication. We cannot establish a training cutoff or rule out exposure.

The original Nano campaign encountered three checker timeouts during both Worker feedback and independent verification. A known-good CPU control also timed out under load. With transparent huge pages disabled for QEMU alone, two smoke checks took about 0.95 seconds each. Replaying the three original artifacts in separate guests found one valid proof, a correct function with an invalid proof, and an incorrect function. None count as completed runs. The table uses fresh same-seed Nano retries on the revised launcher. Those runs and the batching panel also used the expanded arithmetic probe. The first four single-task campaigns used only the 969 single-request cases. Compare timing differences of a few tenths of a second cautiously.

The traces measure requests and tool time. We cannot directly time understanding the language. The receipts record whether the doubling example appeared in an observation, cumulative model request time through the first checker call, each checker verdict and wait, and the independent verification time. For example, on batching seed 55002, DaisyRose spent about 83 seconds in model requests before the first check and passed on that check. On seed 55001 it tried a constructor at the wrong demand index, used the diagnostic to repair the proof and still finished sooner.

## Choosing the ladder clock

Glimmer was close to the quickest recipe on the first task and quickest on the second. We tried a 30-second ceiling with 5 seconds reserved for verification and fresh seeds 55011–55013. It passed all six on its first check. The median was 11.0 seconds for a single reservation and 16.4 seconds for batching. The slowest took 16.7 seconds. We also replaced an irrelevant Python test hint with the standalone checker instruction, so the timing difference cannot be attributed to the clock alone. These are provisional ladder choices. The 120-second protocol remains available for comparing slower recipes.

For scale, the CPU controls for the single reservation took 1.36 seconds for the reference, 1.33 seconds for a parenthesized edit and 1.40 seconds to recheck the original in a fresh guest, including the separate arithmetic probe each time. The first guest reported peak resident sizes of about 49 MiB for AnTT and 12 MiB for the core checker. After the trials we tightened the arithmetic parser to reject malformed applications. All 17 controls retained their verdicts, including the two references matching every accepted submission.

## Choosing the induction

The [loop exercise](../../tasks/reservation-loop/public/task.md) removes the proof equations from the starter. It gives Worker an accumulator-based implementation and asks for a recursive implementation and an agreement proof. Worker chooses the cases and any helper statements. The syntax remains restricted. The guide explains the constructors and provides an unrelated helper signature. For a blind attempt, stop here and use only the public directory.

<details>
<summary>Proof idea and what the verifier checks</summary>

Imagine we start with three free spaces, five requests and zero grants. The loop consumes a pair, moves to two spaces and four requests, and **starts the smaller problem with one grant already counted**. Ordinary induction at zero tells us only what happens if we start the smaller problem at zero.

One way to bridge that gap is to prove that starting with one extra grant increases the final count by one, for *any* starting accumulator. This allows the recursive call in that proof to change the accumulator. Apply the result at zero, then use the induction hypothesis for the smaller grant. The blind reviewer and the [reference](../../tasks/reservation-loop/private/reference/Lib.antt) independently used this argument.

The type `Same` represents equality with explicit certificates of reflexivity, successor congruence, symmetry and transitivity. Its constructors preserve numerical equality. The checker verifies a certificate relating the fixed loop at zero to the submitted grant for all inputs. The separate finite probe interprets only the grant expressions. Equivalence to a loop relies on the loop itself being correct, so the independent check still has a useful job.

</details>

### Five recipes on the loop

We used the same five recipes and guest image as the first two tasks. Each recipe had three fresh starts with seeds 55401–55403, 174 seconds for Worker and 6 seconds reserved for verification. The [receipts](../../results/reservation-loop.json) keep clean completion, proof and arithmetic verdicts, handoff review and timing separate. Medians include the timeout. Times exclude model loading and review.

| Recipe | Verified in budget | Accepted with strict citation review | Median time | Median generated tokens |
| --- | ---: | ---: | ---: | ---: |
| Glimmer 1.5 | 3/3 | 3/3 | 19.8 s | 2,007 |
| Swift-Inkling | 3/3 | 3/3 | 23.1 s | 2,550 |
| Inkling 2 Mini | 3/3 | 3/3 | 38.4 s | 3,922 |
| NemoChonk Nano | 3/3 | 1/3 | 33.2 s | 1,464 |
| DaisyRose-27B | 2/3 | 0/3 | 147.9 s | 11,720 |

All 14 accepted proofs used the same accumulator argument. Thirteen files matched the reference byte for byte. Inkling on seed 55403 introduced a second helper about starting at one and finished the main theorem by cases. Swift on seed 55401 initially dropped a successor at the join between two equalities. It repaired the proof after a type error and took 53.8 seconds. Glimmer needed only one check per seed. Removing the proof cases did little to separate the faster recipes on correctness.

**Why the last two rows differ by column.** We reviewed citations retrospectively. Both successful DaisyRose submissions cited measurements of one file for claims about changed regions or the entire workspace. Two Nano submissions cited a write or edit receipt to say only that file changed. Each receipt supports the scope of its own operation. We treated “only” as a claim about the whole attempt. Reading it as local to the operation would give Nano three accepted handoffs. The independent verifier confirmed the edit boundaries in all four cases.

**Where the timeout went.** DaisyRose on seed 55402 rewrote a fixed constructor and then made the same omission when reconstructing the starter for a diff. The source guard rejected it three times before it reached AnTT. Restoring only that public line in a separate diagnostic exposed a second error in the arguments of `lift`. The guard now shows the line number and expected public text. The change preserves the control verdicts and does not establish that the model would have recovered.

### Ladder selection

Glimmer passed three new seeds, 55411–55413, at a 30-second ceiling after the diagnostic change. Each submission passed on its first check in 18.5, 19.5 and 21.5 seconds respectively, including final verification. The clock reserves 5 seconds for the Verifier. The revised guard gave the same verdicts on the controls and all distinct saved submissions. To repeat the five-recipe experiment with current diagnostics, use the pilot command above with `--tasks reservation-loop --protocol reservation-180-v1 --seeds 55401 55402 55403` and a new output directory for each profile.
