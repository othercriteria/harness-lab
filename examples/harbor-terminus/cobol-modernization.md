# COBOL ledger modernization

Can a local coding agent reproduce what a legacy program actually does? This Terminal-Bench 2.1 task asks for a Python port of a small COBOL ledger. The agent can compile the original and run both implementations. Success means that the accounts, books and transactions files contain the same bytes after a purchase. Upstream labels the task easy and estimates 20 minutes for an expert. [Upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/cobol-modernization)

## Original four runs

Each cell used one warm attempt at seed 19550 on a single RTX 4090. Both profiles used a 32k context window. Worker ran first for each model, with the server kept resident for Terminus-2. Each agent had the upstream 900-second ceiling.

| Model | Harness | Upstream reward | Agent time | Whole trial | Agent finished | Extra ledgers matched |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| Inkling 2 Mini, low effort | Worker | 1 | 73.3 s | 95.6 s | Yes | 3 of 5 |
| Inkling 2 Mini, low effort | Terminus-2 | 1 | 310.0 s | 331.8 s | Yes | 4 of 5 |
| Qwen3.8-27B | Worker | 1 | 900.0 s | 922.5 s | Timed out | 4 of 5 |
| Qwen3.8-27B | Terminus-2 | 0 | 900.0 s | 921.7 s | Timed out | 2 of 5 |

Inkling Worker delivered a passing port in 14 model requests. Inkling on Terminus-2 spent longer comparing short records against the compiled program. It also reproduced unsigned underflow. Qwen Worker investigated numeric conversion, checkpointed five times, and was still comparing its implementation against COBOL when time expired. Harbor successfully graded the saved file. Qwen on Terminus-2 multiplied ordinary amounts by 100. It also spent the last part of its budget cycling through truncated responses, summarization and fallback. Its two extra matches were transactions rejected before any money changed hands. These are individual traces with a fixed run order. [Results and exact profiles](../../results/harbor-cobol-modernization.json)

## What a passing score covers

Two of the three upstream tests check file presence. The third runs the submitted Python program through three successive purchases and checks all three final files. Each model saw the public brief, COBOL source and starter data. Harbor transferred only the submitted Python file to a separate offline verifier with a fresh ledger. The upstream test file was byte-identical after preparation. Controls gave the reference solution reward 1 and the no-op and scripted transfer controls reward 0. [Panel receipt](../../results/harbor-cobol-modernization.json)

We also compared each submitted program with compiled GnuCOBOL on five independent ledgers chosen before inspecting submissions. An ordinary purchase had to preserve an existing transaction, a wrong owner and an absent buyer should leave the ledger alone, and two cases exercised runtime behavior that is easy to lose in translation. For a self-transfer the original debited the account, then stopped with COBOL file status 43 on a second rewrite, before appending a transaction. The process exited with code 1. For a purchase of 12 from a balance of 10 the unsigned decimal field stored 2. Each case counted as a match only if all three resulting files matched byte for byte. [Diagnostic checker](check_cobol.py)

The upstream reference solution matched three of the five ledgers. An independent reader given only public materials produced a sealed Python submission that passed the upstream tests and matched all five ledgers. It exited successfully on the self-transfer where COBOL exited with an error. We record process exits separately from the requested file contents. [Case results](../../results/harbor-cobol-modernization.json)

The supplied purchase is 15 bytes long for a 22-byte input record and refers to an absent book. To see whether agents could handle a *successful* short purchase, we also tried a 15-byte input naming an existing book. This sixth case was added after seeing the starter and the early trials. Inkling on Terminus-2 and Qwen Worker reproduced all three files. Inkling Worker, Qwen on Terminus-2, the upstream reference and the blind reader each differed from the compiled program. This probe is reported separately from the five original comparisons.

## Adding pi and medium-effort Inkling

We kept the task, images, seed, 32k window, wall ceilings and checker from the first panel. The two accelerated Inkling profiles use the same weights and server settings apart from their native effort setting. The medium Worker and Terminus-2 cells shared a resident server. Each pi cell started a server and warmed its own first prompt. The final Qwen Terminus-2 cell used the revised adapter described below. These are single attempts per configuration. [Follow-up receipt](../../results/harbor-cobol-followup-257.json)

| Model | Harness | Upstream reward | Agent time | Agent outcome | Extra ledgers | Short input |
| --- | --- | ---: | ---: | --- | ---: | --- |
| Inkling, low | pi | 1 | 156.4 s | Finished | 4 of 5 | Match |
| Inkling, medium | Worker | 1 | 733.5 s | Finished | 4 of 5 | Match |
| Inkling, medium | Terminus-2 | 1 | 357.6 s | Finished | 4 of 5 | Differed |
| Inkling, medium | pi | 0 | 170.3 s | Response length limit | No artifact | No artifact |
| Qwen3.8-27B | pi | 0 | 218.1 s | Response length limit | No artifact | No artifact |
| Qwen3.8-27B | Terminus-2, revised recovery | 1 | 900.0 s | Timed out | 4 of 5 | Differed |

Medium-effort Worker spent 98 requests and six context resets exploring and testing the port. Against low effort, it gained unsigned underflow and the short-input case at ten times the agent time. Low-effort pi reproduced the same checked behaviors in 156 seconds. On Terminus-2, both Inkling efforts matched the same four full-width ledgers and only low effort matched the short record.

Both failed pi runs ended on an assistant message containing only thinking. Medium-effort Inkling requested and used 5,318 output tokens on its last call. Qwen requested and used 306. Pi 0.83.0 reserves 4,096 tokens against its context estimate, so individual requests can be much smaller than the 8,192-token adapter limit. The verifier received no Python file in either trial. [Bounded pi continuation investigation](https://github.com/othercriteria/harness-lab/issues/258)

## Why Qwen on Terminus-2 kept retrying

The original trial stopped issuing terminal commands at step 15, with 455 seconds left. The final trajectory has 17 steps. Its last two steps contain no commands. We matched the warm-up to the resident server log and counted 60 subsequent backend requests. Of these, 41 ended with a truncated generation, 16 completed normally, two prompts were rejected before generation and the last request had no completed generation timing. The controller logged 35 main-query length warnings. Summary and fallback calls account for the other six truncations. [Per-request backend measurements](../../results/harbor-cobol-followup-257.json)

The adapter advertised a 32,768-token context and an 8,192-token output limit and configured 2,048 tokens of Qwen reasoning. A reply also has to fit in the space left by its rendered prompt. One retry started at 32,640 tokens and generated 128. The next started at 32,721 and generated 45. Harbor 0.27.0 handles a truncated JSON reply by appending the failed turn and a warning to the existing history, then calling the model again. Those retries bypass the proactive summarization check at the start of each agent turn. The successful short summaries each took a prompt of 1,063 tokens, but the follow-up action prompts each carried 32,364 tokens because Harbor reused the unwound history. [Pinned Terminus-2 implementation](https://github.com/harbor-framework/harbor/blob/v0.27.0/src/harbor/agents/terminus_2/terminus_2.py)

The Lab’s Qwen adapter gives a length-limited action one fresh-context retry using the original task and terminal protocol, a recovery notice and the current terminal screen. The workspace, elapsed time and successful-call usage counters carry through. A second length error ends the agent phase with an explicit reason and leaves the artifact available for grading. Proactive summaries on ordinary turns still use Harbor’s implementation. Each recovery emits a controller receipt at `agent/length-recovery.jsonl`; a successful retry is also visible in the trajectory. The receipt distinguishes receiving a reply from successfully executing a command. The backend log remains the source for tokens generated by calls that Harbor discarded. [Qwen adapter](terminus_recovery.py)

The live Qwen retry reduced a 30,832-token action prompt to 2,382 tokens after a length failure. The next reply executed a read of the COBOL source. Twelve more trajectory steps issued tools. The agent still hit the 900-second ceiling, but its saved port passed upstream and matched four of five full-width ledgers. The earlier stock run earned zero and matched two. The fresh request and executed commands demonstrate recovery directly. The score difference comes from one run per version, whose trajectories had already diverged before the reset. [Request sizes, outcomes and artifact digests](../../results/harbor-cobol-followup-257.json)

The CPU controls use Harbor’s actual Chat and JSON parser with scripted model responses. They exercise a normal turn, a truncated turn followed by a parseable action, a repeated length error and cancellation during recovery. From the Lab checkout, run `"$HARBOR_SMOKE_ROOT/.venv/bin/python" examples/harbor-terminus/check_terminus_recovery.py`. [CPU controls](check_terminus_recovery.py)

## Why the GPU went idle between actions

Across the four Terminus-2 attempts, every inter-request gap longer than 10 seconds matched the preceding batch’s requested terminal waits within 0.27 seconds. There were 15 such gaps. The revised Qwen run alone spent 150.0 seconds between model requests. Two batches requested 30.3 and 30.0 seconds and the backend gaps were 30.56 and 30.25 seconds. Harbor sends each command’s keystrokes to tmux and waits out the requested minimum before proceeding. Short waits add up within a batch. [Gap measurements by trial and step](../../results/harbor-cobol-followup-257.json) · [Pinned tmux implementation](https://github.com/harbor-framework/harbor/blob/v0.27.0/src/harbor/agents/terminus_2/tmux_session.py)

Some of this time pays for real terminal work. In medium-effort Inkling step 4, the model requested 10 seconds to compile the public COBOL source and 5 seconds to run the starter. Three offline replays in the same image on one CPU took 0.119–0.136 seconds to compile and 0.0030–0.0034 seconds to run. This gives a concrete case for returning early when the shell confirms completion. Interactive input and genuine slow commands still need their wait semantics. [Completion-aware wait experiment](https://github.com/othercriteria/harness-lab/issues/260)

## Reproduce the extra file comparisons

To prepare this task and its CPU controls in a fresh bulk root, run `poe harbor-setup "$HARBOR_SMOKE_ROOT" cobol-modernization` from the Lab dev shell. [Harbor setup and GPU lifecycle](README.md#set-up-a-task-by-name)

The checker runs inside a fresh container. The two inputs are the public COBOL source and, for a Python replay, a single sealed submission. Use the same prepared agent image for both. The following example assumes a completed trial with a regular `artifacts/app/program.py` file.

```bash
r="$HARBOR_SMOKE_ROOT"
trial="$r/trials/h79-cobol-modernization-cobol-ink-low-001"
src="$r/prepared/cobol-modernization/environment/src/program.cbl"
image=$(jq -r .agent "$r/build/cobol-modernization/images.json")
for implementation in cobol python; do
  mounts=(--mount "type=bind,src=$src,dst=/fixtures/program.cbl,readonly")
  if [[ "$implementation" == python ]]; then
    mounts+=(--mount "type=bind,src=$trial/artifacts/app/program.py,dst=/fixtures/program.py,readonly")
  fi
  docker run --rm --init --pull never -i --network none --read-only \
    --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges \
    --cpus 1 --memory 256m --pids-limit 32 --ulimit fsize=4194304:4194304 \
    --tmpfs /tmp:rw,exec,size=16m,mode=1777 \
    --tmpfs /app:rw,size=8m,uid=10001,gid=10001,mode=0700 \
    "${mounts[@]}" --workdir /app "$image" python -IBS - "$implementation" --short-input \
    < examples/harbor-terminus/check_cobol.py
done
```

For each input, compare the three file digests across implementations. The checker reports the process exit code separately because the public success criterion concerns file contents. [CPU checker](check_cobol.py)
