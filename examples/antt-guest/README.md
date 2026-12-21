# Check a small AnTT proof in a disposable VM

The Lab has two original development exercises in [AnTT](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt), the proof language of Rattle. Both give Worker a short [guide](../../tasks/reservation-proof/public/GUIDE.md), a worked doubling example, and a fixed module with expression holes.

- [Reserve space](../../tasks/reservation-proof/public/task.md) asks for a recursive function and a proof that it grants *exactly* as much as fits. A zero grant is safe but often wrong.
- [Batch two requests](../../tasks/reservation-batch/public/task.md) adds a proof that two successive grants have the same total as one combined request. It changes which argument of addition reduces first. Each run starts from scratch.

The proof ranges over mathematical naturals. The wrapper is fixed. This pilot measures reading and completing a proof scaffold. It makes no claim about executable Rust, fixed-width arithmetic, Rattle's compiler or its verified backend. Upstream estimates [four to six hours to bootstrap that compiler](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md#building-from-source). We used the standalone checker to keep qualification cheap.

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

The control command needs no model. It creates a fresh output directory and prints the task, case, proof verdict, independent behavior verdict and end-to-end seconds. Expect a passing reference, a parenthesized edit, rejection of under- and over-grants, changed premises and missing proofs, rejection of a wrong proof even when the behavior probe passes, and a final passing reference. A refused source has no behavior verdict. The batching task has an extra invalid induction case.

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

1. The outer harness enforces file scope and reconstructs the submitted module from the frozen template. Each hole admits a bounded alphabet of names and applications. The model cannot add imports, axioms, declarations, flags or cache files.
2. For each check, the host appends one source file to the clean initramfs. QEMU starts a disposable KVM guest with 512 MiB RAM and two vCPUs. It has no disks, shared directories, network adapter or GPU. The host bounds QEMU to 2 GiB of address space, 8 CPU seconds, 10 seconds of wall time and 64 KiB per output file. The host process disables transparent huge pages for its own execution. The guest allows virtual memory overcommit inside its fixed RAM budget to accommodate the checker's large stack reservation.
3. Guest PID 1 runs the checker unprivileged. It uses a small term arena, one checker thread, no holes, no opt-in axioms and no native extensions. After elaboration and the fast kernel, `antt-core` rechecks the freshly produced terms with the proved kernel and prints `pilot.certify`. A separate guest repeats the whole process on the final submission. Neither an earlier successful check nor a matching line in console output is sufficient.
4. A separate networkless Bubblewrap evaluator interprets the three grant expressions as a tiny first-order language. It compares against Python integers for 969 combinations of available space, usage and request, including values near 2^64, plus 5,508 two-request cases. It does not run AnTT or a compiled Rattle executable. Review the receipt, actual diff and cited observations independently of the model's account.

The guest reduces exposure to untrusted checker inputs. It does not prove the checker, guest kernel, VMM or build chain honest. A compromised guest could misreport acceptance. The finite probe checks grant behavior independently and cannot validate the proof. See [upstream's trusted base](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md#trusted-base). This checkout includes original fixtures and build instructions. It does not redistribute upstream sources or the guest image.

## What the pilot measured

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
