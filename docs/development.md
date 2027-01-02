# Developing Harness Lab

Run the portable checks from the Lab root. Use a separate topic branch for each change. [Operator setup](operations.md) · [Model credit](model-credit.md)

## Portable developer checks

Enter the pinned dev shell with `nix develop` or direnv. On Linux with
Python 3.13, you can also activate a separate virtual environment and run
`python -m pip install -r requirements-dev.txt`. Run these commands from the
repository root. The flake checks its five tool versions against the CI pins.

| Command | What it runs |
| --- | --- |
| `poe pins` | [Review selected active pins](#review-active-pins) against public releases. Use `--offline` to avoid network access. |
| `poe lint` | Ruff on `harness_lab/`, `scripts/`, all of `tests/` and the ATIF replay example. Also check `examples/` and `tasks/` for likely execution errors without rewriting pinned files. |
| `poe typecheck` | Run ty on the operator, evidence and progress packages, selected campaign and checkpoint code, the test runner and focused tests. The exact list lives in [pyproject.toml](../pyproject.toml) in the Poe `typecheck` task. |
| `poe test` | Run the portable Python selection in [tests/portable.py](../tests/portable.py) in parallel with the standard library. |
| `poe check` | Lint, type checking and portable Python tests. |
| `poe test-js` | Run the pi image cycle and Observatory rendering tests with Node. |
| `poe coverage` | Run the portable Python selection serially under coverage.py, with statement and branch measurements for `harness_lab/` and `scripts/`. |

The [runner](../tests/run.py) uses up to eight processes by default, bounded by
Python’s available CPU count. Use `poe test -j 2` to share a machine or
`poe test -j 1` for ordinary serial unittest output. For a single test or
module, use `python -S -m unittest -v tests.test_runner`. To profile the
portable suite, run `python -S -m unittest --durations 15 tests.portable`.

Register a portable test module once in `tests/portable.py`. For tests that need
the locked environment, a full clone or live services, record the exclusion in
`tests/test_unittest_order.py`. It checks for missing modules and unaccounted
classes in partially selected modules. Keep module and class fixtures together.
Each process can run multiple modules, so clean up
state and avoid shared paths, fixed ports and assumptions about module order.
Spawned processes import test classes by name. Create resources in fixtures
instead of attaching unpicklable objects to cases during discovery.

CI records covered and total statements and branches in each run summary.
Compare runs with the same test selection and source scope. The report measures
the test process. Standalone example commands, subprocesses, Node rendering,
workstation checks and model runs can exercise additional paths. Inspect
callers and runtime evidence before treating an uncovered path as dead code.

Run `poe --help` to list the tasks. To opt in for a clone, run
`poe install-hooks` in the developer environment. The installed hook needs
`poe`, `ruff` and `ty` on the commit process's PATH. With Nix, commit from the
dev shell or use `nix develop --command git commit` from a plain shell.
Both hooks run their full Poe
selection, including files outside the commit. Pre-commit temporarily stashes
unstaged tracked changes, so it checks the indexed versions. Untracked files
remain visible. Both checks are read-only. Use `pre-commit run --all-files` for
a manual check and `pre-commit uninstall` to remove the hook. Tests, coverage,
historical examples, prose checks and Node rendering run separately in CI.

### Review active pins

Run `poe pins` before freezing a new comparison series or refreshing the
Worker runtime. This is an on-demand developer check. It sends unauthenticated
release queries to PyPI, npm and GitHub. It reads no experiment inputs and
installs nothing. Use `poe pins --offline` to see the checkout and the
[previous decisions](pin-review.toml) without contacting those services.

The report covers Harbor, mini-SWE-agent, DSPy, both OpenCode CLIs, pi and the
`nano-llama-server` flake output used by Glimmer. It reads each current pin from
the displayed source. The second line shows the last reviewed pair and the
reason to wait. A new pair shows `review`. A matching deferral shows
`deferred` until its stated trigger, and identical versions show `same`.
For llama.cpp, the report looks through the ten most recent GitHub releases
and selects the highest numbered `b` build with the exact Ubuntu CUDA 12.8 x64
archive the flake uses. A stable tag can point to an older nightly. The
presence of a matching archive says nothing about runtime compatibility.
A lookup or pin failure reports
`unavailable` and exits nonzero after checking the other rows.

1. Read the release notes and check the affected boundary. For Harbor,
   resolve the whole controller environment in a scratch directory. For pi,
   inspect session events and replay tool calls. For mini-SWE-agent, exercise
   bootstrap and `tests.test_tool_definitions` in a candidate environment.
   For llama.cpp, check the archive layout, CUDA libraries, template, sampler
   and speculative decoding with a new recipe.
2. Adopt on a separate branch, defer with a concrete revisit trigger, or
   retire the active entry. Update the reviewed pair and date. Keep historical
   receipts intact and finish a frozen comparison on its original versions.
3. Handle security advisories immediately through the affected project's
   security channel. This check covers direct release metadata only. It
   cannot clear a release, its transitive dependencies or archived pins
   for safe use.

The [Harbor 0.30.0 rehearsal](../examples/harbor-terminus/glimmer-replay.md#controller-upgrade)
used a fresh Python 3.13 environment. Resolve the whole controller when moving
this pin. Updating Harbor alone conflicted with the old framework client.
Run the [pi bridge check](../examples/harbor-terminus/pi.md#prepare-the-controller)
separately when changing the CLI. Keep an earlier comparison’s environment
and output directory intact.

The December 2026 review covered two runtime pins.

- Worker and the [Harbor mini comparison](../examples/harbor-terminus/mini.md)
  share [mini-SWE-agent 3.1.0](https://github.com/SWE-agent/mini-swe-agent/releases/tag/v3.1.0).
  Worker selects `full` so its checkpoint logic owns the live message list.
  Mini uses upstream `compact` with an explicit context window. Run
  `.venv/bin/python -m unittest tests.test_harbor_mini tests.test_offline_prompt tests.test_context_checkpoint tests.test_pressure_recovery`
  after syncing the lock. Check the modules imported by a full-context Worker,
  update the shared `mini_runtime` manifest and digest in the delegate catalog,
  and register a scratch package. Earlier study freezes keep their original
  hashes. New packages bind the updated mini files at registration.
- [llama.cpp v1.2.0](https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0)
  points to `b13368`, older than the Lab’s `b13494`. Through `b13526` the
  Glimmer changes cover [video sampling](https://github.com/ggml-org/llama.cpp/pull/35170)
  and [vision accumulation](https://github.com/ggml-org/llama.cpp/pull/35195).
  The latter addresses an observed Vulkan failure. The [CUDA projector comparison](studies/backend-placement.md) through
  `b13895` found a placement regression at the registered Glimmer fit target.

### Check a documentation change offline

From the checkout root with Python 3.13, run these checks without installing dependencies.

```sh
python3 -S scripts/check_docs_spacing.py
python3 -BS -m unittest tests.test_docs_links tests.test_docs_ladder
```

The portable suite follows inline Markdown links from the root README, SNAPSHOT, guides and examples. It checks local paths, links to this repository’s `main` branch and fragments on Markdown headings written with `#`. Use simple inline destinations and percent-encode spaces. The check skips fenced code, task briefs, external URLs and links pinned to historical revisions. It covers the conventions here, leaving reference links, HTML anchors and complex Markdown for manual review.

The [working ladder](ladder.md#working-ceilings) must list each [selected task](../configs/ladder-recipes-v2.json) once. Keep the public brief link and ceiling in seconds in the first two columns. Check the model, evidence and interpretation against the selection receipts yourself. Rehearse affected CPU examples and check the recorded result as well as the process exit. The [trace replay](../examples/replaying-worker-trace/README.md) succeeds by reproducing a rejection.

### Workstation checks

On x86-64 Linux with Nix and direnv, review the checkout’s `.envrc` and allow it
with `direnv allow`. In the project dev shell, run `uv sync --locked` once
to install the runtime needed by full test discovery. If the workstation’s
shared uv cache is unavailable, use `uv sync --locked --cache-dir .cache/uv`.
Then run `./lab check` from the repository root.

The command runs the shared lint, type and Node checks, then full Python
discovery using the checkout’s virtual environment. Use `./lab check -j 1`
to serialize both Python tests and fixture checks. Setting
`MEMORY_SCOPE_LIVE_ROOT` or `LAB_TEST_HOST_GUARD=1` enables live host tests
and forces serial Python discovery. Those tests ordinarily appear as skipped.

The fixture stage runs independent eligible tasks concurrently and reports
them in catalog order. Within each task it runs the trusted authored starter
and reference in order, each in a separate temporary workspace. It checks
public and acceptance suite counts, outcomes and unchanged fixture bytes. It
names each task requiring isolated evaluation or outer adjudication. Those
tasks have no host validation result. A failed stage returns a nonzero exit
status. To inspect the fixture test counts and
outcomes, run `python scripts/check_fixtures.py --host-eligible --report fixture-report.json`.

For a wider inventory, run `ty check harness_lab`, `ruff check examples tasks`
and `ruff format --check harness_lab scripts tests examples tasks` separately.
These commands reach beyond the enforced checks and include historical
source and frozen fixtures. Preserve their recorded bytes when addressing findings.

## Importing shared Python code

Import shared modules by their package names, such as `harness_lab.bounded_diff` and `harness_lab.observatory.diff`. This works from the repository root and when launching a script by filename with `python -S` from another directory. For filename launches, Python searches the script’s directory first. A single bootstrap there loads the sibling package. [Filename bootstrap](../scripts/harness_lab.py)

Capital `-S` skips Python’s automatic `site` initialization. The receiver uses it to exercise preparation and replay with the standard library and the checked-out Lab sources. For example, try `python3 -S scripts/delegate_job.py prepare --help` before installing any dependencies. Actual Worker execution uses the locked virtual environment. The execution boundary for submitted code is the sandbox. [Python startup options](https://docs.python.org/3.13/using/cmdline.html#cmdoption-S) · [Receiver checkout](receiver-checkout.md)

Use `./lab --help` in a configured checkout to discover operator commands. For example, `./lab observe --help` includes the Harbor source options, `./lab registry --help` lists the weight and timing commands, and `./lab results --help` describes campaign summaries. The receiving guide uses filename entry points so it also works from outside the Lab checkout. [Receiving guide](receiving-repository.md)

Run package tools from the Lab root with `python -m`. The dispatch replay is `harness_lab.inference.backtest_dispatch`, the residency analysis is `harness_lab.inference.residency`, and reviewed application is `harness_lab.delegation.apply`. Each accepts `--help`. The outer evaluator copies its standalone Git object reader from `harness_lab.verification` into the isolated grade environment. [Git verifier](../harness_lab/verification/git.py)

### Choosing a command boundary

Keep reusable logic in the owning package. Use a filename launcher when a caller needs a stable path outside the checkout, such as a receiving agent or a process started from frozen inputs. Import the package directly in tests. The shared bootstrap handles the filename case without a second path insertion.

| Paths in `scripts/` | Reason to keep them |
| --- | --- |
| `environment.sh`, `harness_lab.py` | The flake and direnv share the environment settings. Python filename launches share the package loader. |
| `lab.py`, `observe.py`, `progress_inspect.py` | The [operator CLI](../harness_lab/operator/cli.py) routes Lab commands. The standalone readers support direct use without direnv. Both Observatory paths call the same server. |
| `delegate_job.py`, `delegate_stage.py`, `delegate_landing.py`, `export_issue_context.py` | Receiving, staging and receipt instructions use explicit paths. Only the outer [issue exporter](../harness_lab/delegation/issue_context.py) needs GitHub access to prepare a packet. |
| `launch_pilot.py`, `serve_trial.py`, `run_trial.py`, `prefix_warmup.py` | Separate campaign, server and trial processes. The server launches the last one against a live endpoint with a bounded timeout. The offline `lab.py prefix` command only builds a request. |
| `guarded_host.py`, `with-readonly-receiver`, `gpu_lease.py`, `with_*.py` | Keep host boundaries explicit. The trusted diagnostic re-executes its own file under `python -I` to check kernel limits. The shell wrapper changes mounts. GPU launches enforce lease, memory and service policy. Use `gpu_lease.py -- COMMAND` only for trusted historical wrappers that predate the recovery latch. |
| `check_docs_spacing.py`, `check_fixtures.py`, `check_observatory_node.py` | CI, host checks and isolated review use these separately. For an untrusted Observatory change, run the [Node checker](../harness_lab/verification/observatory.py) with `--candidate`, `--baseline`, `--output` and distinctive `--assertion` text. Use physical directory paths and a fresh output. Inspect both results. |
| `analyze_resource_allocation.py` | CI reproduces the calculations byte for byte, including the digest of the script itself. |

The [serial selection study](../results/serial-selection-001.json) ended with issue #58. To repeat its calculation, run `python3 -BS scripts/analyze_serial_selection.py` in a checkout of [the last revision with the standalone analysis](https://github.com/othercriteria/harness-lab/blob/4cb81245976ee9d5e60747a1b5a94d49e1f5ec82/scripts/analyze_serial_selection.py). The issue-selection fixture and the [objection replay](../examples/replaying-review-objections/README.md) likewise use their own historical exporter sources.

### Maintaining a frozen Worker package

Standalone campaigns capture the full scripts directory and select modules from the [standalone list](../harness_lab/runtime-files.txt). The [ladder grader pilot](ladder.md#task-graders) narrows the grader portion for three tasks. Both campaign and trial snapshots record the exact module list they ship in `harness_lab/runtime-files.txt`. The campaign runs from that copy with the original environment’s Python. Use `sys.executable` for children so they inherit the same environment. There is no `.venv` inside the snapshot.

Delegated registration uses two smaller lists. The [delegated modules](../harness_lab/delegated-modules.txt) cover the detached job, both host profiles, inference, Worker tools, verification and artifact collection. The [entry points](../harness_lab/delegated-entrypoints.txt) cover scripts launched by filename. Registration writes the selected module names to `runtime/harness_lab/runtime-files.txt` so later campaign and trial copies keep the same inventory.

When adding shared runtime code, update both module lists. For an operator-only import used by a captured script, update just the standalone list. Exercise the copied launchers with `python3 -BS -m unittest tests.test_script_interfaces`. A source snapshot alone lacks resources such as the Observatory web assets and the installed environment. Keep the delegated list sorted. For a new delegated launcher, update the entry points and exercise the copied script. Run `python3 -BS -m unittest tests.test_delegate_runtime tests.test_delegate_package`. The [import check](../tests/test_delegate_runtime.py) follows ordinary imports, including relative imports and those inside functions. It records which branches only run during preparation, registration or standalone experiments. Review those exceptions when a branch becomes reachable from a delegated job. Filename launches and dynamic imports need explicit coverage.

Each package receipt records the hashes of the files actually copied. Later verification uses that receipt, so an older package can still be checked with its original set of files. The sandbox mounts the individual Worker payload from the frozen package. [Registration](../harness_lab/delegation/package.py) · [Receipt verification](../harness_lab/delegation/receipt.py)

## Integrate through a pull request

Give each independently reviewable change its own branch and worktree. For example, run `git fetch origin` and `git worktree add -b fix-viewer ../lab-fix-viewer origin/main`, then edit, check and commit in `../lab-fix-viewer`. This lets CPU checks and documentation review proceed while another worktree owns a GPU experiment. For Worker landings, verify the frozen inputs before applying the patch and carry the review receipt, contribution scopes and [landing trailers](operations.md#attribution-for-landed-worker-contributions) into the landing commit and PR.

Push the topic branch and open a PR against `main`. The Maintainer can review and merge their own PR once its branch is current and the GitHub Actions job `Portable checks` passes. If another PR lands first, merge the latest `origin/main` into the topic, resolve any conflicts, push and wait for the new check. For a failed check, inspect the failing step, reproduce it locally and push the fix. Rerun a transient infrastructure failure on the same revision. A regression discovered after merge goes through a revert PR with the same check.

The `Reviewed integration on main` ruleset covers `refs/heads/main`, requires a PR with zero required approvals and an up-to-date `Portable checks` result from GitHub Actions (app ID `15368`), and blocks deletion and non-fast-forward updates. It has no bypass actors. If the rule itself prevents recovery, a repository administrator can record the blocker and rationale in the issue or PR and edit the affected requirement under **Settings → Rules → Rulesets**. Restore any temporary exception, verify the rule on a fresh PR and record the final setting. [Repository ruleset](https://github.com/othercriteria/harness-lab/rules/28769036)

### Retire merged topic branches

GitHub automatically deletes the remote head branch after a pull request merges. Use a new topic branch from current `origin/main` for the next change. Local branches, worktrees and the durable Worker evidence have independent lifetimes. Run `git fetch --prune origin` to refresh local remote-tracking refs.

For an older remote branch, check that it is unprotected, has no open PR and still points at the exact head of a PR merged into `main`. Verify that the head is an ancestor of current `origin/main`. A squash merge can have a different commit ID. In that case, verify that the PR landing is on `origin/main` and compare the complete tree IDs with `git rev-parse '<head>^{tree}' '<landing>^{tree}'`. Matching trees establish that the tracked contents and file modes reached the landing. Preserve ambiguous branches and any tip with subsequent work.

When pruning a verified remote ref, bind the deletion to the checked head SHA. For example, `git push --force-with-lease=refs/heads/TOPIC:CHECKED_SHA origin :refs/heads/TOPIC` rejects a deletion if someone has since moved the tip. Check linked worktrees and uncommitted files separately before retiring a local checkout.
