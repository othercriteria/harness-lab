# How much margin did a timing win have?

**Two fixed eigenvalue implementations won every paired batch.** One failed three of ten upstream regrades. Its smallest speedup across sizes was 1.036×. The other passed five of five and had at least 1.700× speedup at every size. A win count alone hides that difference.

Try the [offline reader](timing_report.py) from the repository root with Python 3.13. The [example receipt](../../results/harbor-timing-mjcf-364.jsonl) contains the measurements and two pytest transcripts for the MuJoCo reference. No Docker, model, NumPy or simulator is needed to read it.

```sh
python3 -BS -m examples.harbor-terminus.replay_timing report results/harbor-timing-mjcf-364.jsonl
```

Read `upstream_counts` for outcomes under the task's own rules. Read `paired` for an independent diagnostic on the same file. The MuJoCo example averaged 48.1% of reference time. All 12 final states passed the upstream comparison. The largest absolute component error was about 3.72 × 10⁻⁶ even though the upstream log printed a state difference of 0.0000.

## Five files, no new model attempts

[Measurements and hashes](../../results/harbor-timing-replay-364.json) · [Eigenvalue submissions](largest-eigenval.md) · [Simulation and scratch reconstruction](scientific-tasks.md)

| Eigenvalue file | Upstream passes | Faster paired batches | Per-size median speedup range |
| --- | ---: | ---: | ---: |
| Swift, original | 7/10 | 54/54 | 1.036–1.108× |
| Swift, offline rerun | 0/5 | 41/54 | 1.000–2.144× |
| Varloop, offline rerun | 5/5 | 54/54 | 1.700–4.237× |

The two Swift rows use **different files and image IDs**, even though the trial names match across archives. The second file was fast on 2 by 2 inputs but close to parity above that size. Its size 9 median was 0.99978× before rounding. All three files passed the 103 additional correctness checks without observed input mutation. The original Swift file was selected for extra regrades after seeing the other two results.

| MuJoCo file | Upstream passes | Paired mean time relative to reference | Pairs at or below 60% | Maximum absolute component error |
| --- | ---: | ---: | ---: | ---: |
| Upstream solution | 2/2 | 48.1% | 12/12 | 3.72 × 10⁻⁶ |
| Reconstructed scratch candidate | 0/2 | 65.6% | 1/12 | 5.34 × 10⁻¹⁵ |

The scratch candidate was never submitted. We tested the reconstructed XML alongside the unchanged original reference. It matched the state comparison on all seeds. Both upstream regrades missed only the speed target. A separate synthetic Python file that raised on import produced an incomplete diagnostic and an incomplete pytest run.

These are repeated measurements of selected files. We ran one file at a time on a shared host, without adjusting for load. The results give no estimate of how often a model would write each file.

## Collect a new receipt

Use a trusted local verifier image from [task setup](README.md#set-up-a-task-by-name) and an independently recorded digest of the file you intend to measure. Only run on a host with Docker and cgroup v2. The following examples use the recorded images and files. Set `EIGEN_TRIAL` to the **offline rerun** Swift trial and `MJCF_TRIAL` to the upstream solution trial.

```sh
python3 -BS -m examples.harbor-terminus.replay_timing collect largest-eigenval \
  "$EIGEN_TRIAL/artifacts/app/eigen.py" \
  --sha256 9d449a460a9320c8c301a49c351bddcaaa45179f6d4d812101664a4b146d538d \
  --regrades 5 --output eigen.jsonl

python3 -BS -m examples.harbor-terminus.replay_timing collect tune-mjcf \
  "$MJCF_TRIAL/artifacts/app/model.xml" \
  --sha256 2ac2ab83829b99800c0223dd30fa8e34baa348527915f3e5c7bd576a08d3fac5 \
  --regrades 2 --output simulation.jsonl
```

For a fresh build, add `--verifier-image` with the full local `sha256:` ID from the task's `build/TASK/images.json` verifier field. The [runner](replay_timing.py) checks the pinned tests and launcher in the container. It refuses a missing or altered MuJoCo reference. Use `--reference` to point to the original `model_ref.xml` if stored separately. Substituting a known good reference for one lost or changed by the agent would answer a different question.

Each collection runs one paired diagnostic followed by zero to 20 upstream regrades. The default is zero. Choose a new output file. The runner snapshots the bounded inputs once and writes the plan, then one JSON line per completed invocation. Keep this file locally. Raw pytest output can contain source code. The published summary retains hashes, outcomes, margins and resource readings. Only the upstream solution's MuJoCo receipt is published in full.

## What the comparisons mean

- **Eigenvalues, higher is faster.** Upstream requires strictly faster median time at every size, timing the reference first on seed 0. The [paired probe](audit_eigen.py) uses seed 24026 for correctness and 24027 for timing. For each size from 2 through 10, it generates six batches of 100 matrices. Both functions get separate copies of identical inputs. The reference goes first on even batches. The reader checks the raw nanosecond samples against each batch median, then takes the median of the six reference/candidate ratios per size.
- **MuJoCo, lower is faster.** Upstream uses an uncontrolled random correctness seed and separate blocks of 20 timing draws, trims 5% from each tail and averages ratios. The [paired probe](audit_mjcf.py) uses the upstream simulator on matching seeds 0 through 11, candidate first on even seeds. It reports the untrimmed mean of the 12 candidate/reference ratios. The target is 0.60. Each pair records both the maximum absolute state error and NumPy's `allclose` with the upstream absolute tolerance of 10⁻⁵ and default relative tolerance. The two measures answer different questions.

Each run uses a fresh offline, unprivileged container, a read-only root, disposable input copies, one BLAS and OpenMP thread, 4 GiB of memory and no swap. The [bootstrap](timing_container.py) checks effective cgroup limits before execution. Upstream and MuJoCo use 2 CPUs and 256 PIDs. The eigenvalue diagnostic retains its original 1 CPU and 64 PIDs. We run the prepared pytest command unchanged, outside Harbor's reward wrapper. The tighter 180-second wall limit and 150/160-second soft/hard CPU limits suit these short checks. Timeouts, truncated logs, missing cases and inconsistent exit codes remain visible as incomplete measurements. A missing scheduled row invalidates a complete report. A bootstrap failure stops collection and leaves earlier rows on disk.

The reader checks transcript hashes and the expected pytest cases, including every parameterized size. It cannot authenticate a modified receipt or prevent a submission from interfering with in-process measurements. Neither path changes a Harbor reward.
