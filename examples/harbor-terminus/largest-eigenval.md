# Can Worker beat NumPy on small matrices?

[Terminal-Bench 2.1’s eigenvalue task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/largest-eigenval) starts with a correct Python function. It returns an eigenvalue of maximum magnitude and a corresponding eigenvector. The matrices are real and may be nonsymmetric, so the answer may be complex. Worker must make the function consistently faster on matrices up to 10 by 10.

## How much does a timing win tell us?

**The unchanged starter beat itself in 27 of 54 batches.** In the upstream verifier it won four of nine sizes and earned zero. The verifier checks the eigenvector equation and dominance at each size from 2 through 10. It then compares the median time for 100 calls with the reference median at each size, always timing the reference first. A single loss costs the entire reward. The public script prints times for even sizes and omits the dominance check.

We kept that score and [replayed the submitted module](audit_eigen.py) separately. For each size we ran six new batches of 100 matched matrices, alternating which function went first. We also checked 103 inputs, including size 1, zero matrices, transposed arrays, a complex pair, a tie and a defective matrix. Either member of a tied maximum was acceptable. These cases test specific risks and give no guarantee for extreme scales or ill-conditioned inputs.

Both the upstream reference submission and a sealed independent first solution passed all 27 upstream cases, passed all 103 supplemental cases and beat the starter in all 54 batches. They took different routes. The reference used Eigen through `eigenpy`. A fresh reviewer with only the brief and two public files bypassed NumPy’s general input checks and output conversions through a private eigensolver interface. That route depends on the NumPy version. Workers saw neither solution.

## Worker attempts

One warm attempt per profile at seed 24026 and 32K context, with 900 seconds each for the agent and verifier. All three Workers that submitted passed the 103 supplemental correctness cases. Each Worker had up to 256 requests, 256 tool calls and 131,072 generated tokens. The model loading and prefix warmup times are separate. The last column gives the range across sizes of the median reference-to-submission time ratio over six batches. Larger is faster.

| Worker | Agent | Verifier | Requests | Upstream cases | Reward | Faster batches | Speed ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Swift Inkling | 180.2 s | 6.5 s | 24 | 26/27 | 0 | 54/54 | 1.04–1.11× |
| Stock Inkling | 47.7 s | 6.4 s | 14 | 27/27 | 1 | 54/54 | 2.44–4.87× |
| Varloop | 30.9 s | 6.4 s | 12 | 27/27 | 1 | 54/54 | 2.15–3.56× |
| DaisyRose | 900.0 s | 6.9 s | 47 | Crashed | 0 | — | — |

**Swift Inkling** kept NumPy’s eigensolver and called the array’s own `argmax` method. Its public test script showed wins at all five even sizes. In the verifier the 6 by 6 case took about 36 µs against 33 µs for the reference. That single comparison determined the score.

Worker interrupted five reasoning loops. Swift also issued the same timing command ten times, eight after saving its final file. Each command timed 500 calls on one new random matrix of size 10. Each returned a different measurement. None timed the reference or tested another size. Swift submitted when asked to checkpoint and acknowledged timing variability.

**Stock Inkling and Varloop** both inspected the installed packages, found `eigenpy` and used its general solver. Stock reused a solver object and fell back to NumPy on exceptions. Varloop created a solver per call. Both checked 1,000 random inputs at five sizes before submitting. Stock checked both dominance and residuals, while Varloop checked residuals. Neither tested every size in its own timing comparison.

Swift and Varloop both tried to install SciPy. Both piped the output through `tail`, so the shell returned zero even though installation failed. Varloop then checked the installed packages. Swift stayed with NumPy.

**DaisyRose** tried to call LAPACK through `ctypes`. It repeatedly inspected the bundled library to identify the routine and calling convention. Of three checkpoint requests and three repairs, only the second repair returned a summary. All five other replies hit the 2,048-token limit.

The successful summary preserved a false premise. DaisyRose expected a speedup from skipping left eigenvectors, but [NumPy 2.3.0 already requests only right eigenvectors](https://github.com/numpy/numpy/blob/v2.3.0/numpy/linalg/umath_linalg.cpp#L2407-L2412). The first implementation missed the library and silently ran the fallback. After fixing the path, it passed scalars by value to the Fortran routine and the process crashed. A Python exception handler could not catch that failure.

After another reset, `python eval.py 2>&1 | tail -30` exited zero with no output. The Worker reran it and explicitly printed the Python status, exposing exit 139. It timed out without a handoff. The verifier segfaulted on the first correctness case and the separate audit exited 139 before returning data.

DaisyRose also tried to install Numba. Each of the three failed installations took about 8 seconds. [Issue #328](https://github.com/othercriteria/harness-lab/issues/328) tracks the offline behavior. No Worker triggered the new [workspace rejection hint](https://github.com/othercriteria/harness-lab/pull/327) on this task.

## Repeating the same tests

**Swift’s unchanged file passed the complete suite in 8 of 10 replays.** It lost size 3 in one run and sizes 6 and 9 in another. Stock, Varloop, the upstream solution and the blind submission each passed all ten times. The unchanged starter passed none. All losses were timing failures.

We added this diagnostic after seeing Swift’s narrow loss. We ran the original pytest command ten more times on each of the six files that completed the supplemental audit. Each invocation got a fresh offline verifier container with the same image and a two-CPU quota. We rotated the starting file each round. We left DaisyRose’s crash out of the timing comparison and kept its original failure.

This measures how the grader treats a fixed implementation. Each model still had only one attempt. The difference between a marginal win and a large one matters here, even when two implementations earn the same binary reward.

## Offline rerun

Three Workers in the original panel spent about eight seconds each trying to install unavailable packages. The upstream task permits system installs. Our offline verifier receives one file and starts in a fresh container. We now tell the solver which file transfers and that extra installs stay behind. We kept the scoring rules, public script and verifier tests intact. A fresh reader reviewed the delivery wording. The original sealed blind submission again passed all 27 upstream cases.

We measured the [runtime defaults](README.md#offline-package-installation) separately, using a fresh networkless container per command. Each cell is a single observation including pip startup.

| Requested package | Original | Version check off | Index off | Both off |
| --- | ---: | ---: | ---: | ---: |
| SciPy, unavailable | 7.90 s | 7.86 s | 0.40 s | 0.38 s |
| Numba, unavailable | 7.90 s | — | — | 0.38 s |
| Already installed oracle dependency | 0.44 s | — | — | 0.40 s |
| NumPy from staged Raman wheels | — | — | 2.19 s | 2.32 s |

**Disabling the index removed all five retries.** For SciPy, pip’s diagnostic shrank from 1,797 bytes to 217 and still exited 1. The missing packages and staged wheel ran under the Worker UID. The already installed package ran as root, matching the oracle. The staged image already disabled the index. Our first import probe reused a Python process started before its user site existed. A fresh interpreter verified the installed version in both staged runs.

We applied the manifest transformation to all 26 registered tasks and checked both environments. Only the eigenvalue task got a new scored panel. The [rerun receipt](../../results/harbor-pip-328.json) records the probes, controls and four fresh attempts with the original profiles, seed and budgets. The rebuilt images have different IDs but identical filesystem layers and Docker configuration for each role. The prompt changed alongside the pip defaults, so differences between attempts cannot isolate the effect of either change.

We also repeated `python -m pip install scipy 2>&1 | tail -2` under Bash with the Worker UID. Pip exited 1 and `tail` exited 0. The pipeline returned 0 by default and 1 with `set -o pipefail`. We preserved shell behavior. A zero exit status on this pipeline alone says nothing about whether SciPy was installed.

| Worker | Agent | Verifier | Requests | Upstream cases | Reward | Faster batches | Speed ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Swift Inkling | 122.3 s | 6.5 s | 20 | 23/27 | 0 | 41/54 | 1.00–2.11× |
| Stock Inkling | 438.5 s | 6.4 s | 53 | 21/27 | 0 | 31/54 | 0.98–7.22× |
| Varloop | 258.1 s | 6.4 s | 68 | 27/27 | 1 | 54/54 | 1.69–4.08× |
| DaisyRose | 294.7 s | 6.3 s | 19 | 27/27 | 1 | 54/54 | 2.24–3.85× |

All four Workers submitted and passed the 103 supplemental correctness cases. None attempted a package installation. Only the controlled probes measured the speedup from failing fast. This panel cannot tell us how much time the setting would save in typical use.

Swift and Stock both sped up 2 by 2 matrices with a closed form and kept NumPy’s standard solver for larger matrices. Both acknowledged the limitation. Stock correctly reported zero failed residual checks on 1,500 random matrices, but its cited observation showed a worst relative residual of 6.43 × 10⁻¹⁴, above its claimed bound of 1.4 × 10⁻¹⁴.

Stock’s first checkpoint identified seven runs of the same comparison between equivalent functions. Their variable names differed. Their operations were identical. The [offline repeat diagnostic](repeated-actions.md#same-request-varying-results) now groups those seven requests even though each returned different times.

Varloop spent dozens of calls testing variations on numerical methods and reached a checkpoint at request 39. It found the same private NumPy interface as the withheld blind solution and edited the file at tool 66. It cited the public timings accurately for the five even sizes and disclosed the dependency on a private API. The grader and supplemental batches independently confirmed wins at all nine sizes. Its previous success used a different library and took 30.9 seconds.

DaisyRose found `eigenpy` with `pip list` at tool 4. It tried a lower-level interface too, but returned to the working solver after a checkpoint. It checked residuals on 806 inputs and dominance on the 800 random ones. It identified that its NumPy fallback would lose the speed advantage if the library were missing in the verifier.

Both panels produced two passes. Only Varloop passed twice. It is hard to infer recipe quality from these attempts, especially given the influence of package discovery and the change in what the solver was told.

**One of Swift’s ten regrades earned full credit despite no consistent improvement above size 2.** Stock passed zero of ten. Varloop, DaisyRose, the upstream solution and the sealed blind submission each passed ten of ten. The starter passed zero. We used the same fixed-file replay procedure as before and kept all original rewards. These 70 regrades measure timing variability on seven files, not additional Worker attempts.

## Reproduction and scope

New preparations use the [revised delivery wording](#offline-rerun). To reproduce the original setup, use the Lab at [`93b4909`](https://github.com/othercriteria/harness-lab/tree/93b4909) in a separate checkout. Follow the [setup guide](README.md#set-up-a-task-by-name) with a new bulk root.

```sh
poe harbor-setup "$HARBOR_SMOKE_ROOT" largest-eigenval
```

Append `largest-eigenval worker --profile PROFILE --seed 24026` to the restoring [warm attempt command](README.md). The [original panel receipt](../../results/harbor-largest-eigenval.json) records the profiles, image digests, trial IDs, test outcomes and supplemental timing ratios. In the pytest transcript, count parameterized cases individually. The [CTRF summary](README.md#verifier-case-counts) collapsed those 27 cases into three test names on this run.

The upstream brief allows package installs and other languages. This offline adaptation has a narrower delivery boundary. Both images start from the same pinned Python 3.13.7 and NumPy 2.3.0 image with the upstream solution’s `eigenpy==3.10.3` dependency preinstalled. This makes the library discoverable. Internet downloads are unavailable. Only `/app/eigen.py` crosses into the clean verifier. Auxiliary modules and changes to the solver environment do not transfer. The scripted transfer control replaced the module with a marker, which reached the verifier and failed at import as intended.

The task has a one-CPU quota. The separate verifier has two CPUs and 4 GiB, with OpenBLAS and OpenMP defaulting to one thread in both environments. Supplemental replays used the verifier image with one CPU, no network, a read-only submission and fresh processes for each submission. No replay changed a Harbor reward.

To repeat the supplemental check on an inspected, regular artifact file, set `TRIAL` to its trial directory and run from the repository root. This executes the submission only inside a disposable container.

```sh
image=$(jq -er '.verifier' "$HARBOR_SMOKE_ROOT/build/largest-eigenval/images.json")
docker run --rm --pull=never --network none --read-only --cap-drop ALL \
  --security-opt=no-new-privileges --cpus=1 --memory=4g --memory-swap=4g \
  --pids-limit=64 --user 10001:10001 --ulimit cpu=480:500 \
  --ulimit fsize=16777216:16777216 --tmpfs /tmp:rw,noexec,size=64m \
  --tmpfs /app:rw,noexec,size=64m,mode=1777 \
  -e OPENBLAS_NUM_THREADS=1 -e OMP_NUM_THREADS=1 \
  -v "$TRIAL/artifacts/app/eigen.py:/app/eigen.py:ro" \
  -v "$PWD/examples/harbor-terminus/audit_eigen.py:/audit.py:ro" \
  --entrypoint /usr/local/bin/python3.13 "$image" -IB /audit.py
```
