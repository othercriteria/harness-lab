# COBOL ledger modernization

Can a local coding agent reproduce what a legacy program actually does? This Terminal-Bench 2.1 task asks for a Python port of a small COBOL ledger. The agent can compile the original and run both implementations. Success means that the accounts, books and transactions files contain the same bytes after a purchase. Upstream labels the task easy and estimates 20 minutes for an expert. [Upstream task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/cobol-modernization)

## Results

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
