# Run pi on a prepared Harbor task

The Lab runs pi 0.83.0 with its own system prompt, conversation loop, tool schemas, file editing and final response. Each of its four tools operates inside the offline task container. The verifier receives the same submitted files as it does from Worker and Terminus-2.

## Prepare the controller

Use the Lab dev shell with Node 24.19.0. Set `HARBOR_SMOKE_ROOT` to a new bulk directory. Stage the controller while network access is available.

```sh
example="$PWD/examples/harbor-terminus"
poe harbor-setup "$HARBOR_SMOKE_ROOT" polyglot-rust-c
mkdir -p "$HARBOR_SMOKE_ROOT/pi"
cp "$example/pi/package.json" "$example/pi/package-lock.json" "$HARBOR_SMOKE_ROOT/pi/"
npm ci --prefix "$HARBOR_SMOKE_ROOT/pi" --cache "$HARBOR_SMOKE_ROOT/npm-cache" \
  --ignore-scripts --no-audit --no-fund
```

Under the restoring GPU transaction described in the [Harbor guide](README.md), use this as the client command. Each invocation needs a fresh label. The default profile loads Qwen. The Inkling invocation selects its 32k profile explicitly.

```sh
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" pi-qwen-001 polyglot-rust-c pi
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" pi-inkling-001 polyglot-rust-c pi \
  --profile inkling2-mini-b12966-32k-q8kv-fit1536
```

The task declares a 900-second agent phase. Model loading, a one-token warm-up using pi's first prompt and tools, and verifier execution have separate clocks. The scored CLI starts a fresh session. The controller requests medium thinking in pi. The local provider uses the backend's thinking template and sends the Qwen recipe's 2,048-token reasoning budget. Inkling uses its backend default. Both use temperature 0.6 and seed 19550. The Harbor pi adapter allows 8,192 generated tokens per response, 128 model requests and up to 60 seconds per shell operation, all subject to the agent deadline.

## Inspect an attempt

Harbor Observatory shows pi's model, phase limits and native ATIF steps. For the underlying evidence, open these paths under `trials/<name>/`.

| File | What it records |
| --- | --- |
| `timing.json` | Effective Harbor phase limits and, after completion, elapsed trial time |
| `agent/pi/request-001.json` | Effective request to the owned model endpoint, including the four tool definitions |
| `agent/pi/sessions/*.jsonl` | pi's native append-only session, including tool observations and the final message |
| `agent/trajectory.json` | ATIF projection using Harbor 0.27.0's pi session reader |
| `result.json` and `verifier/ctrf.json` | Independent verifier reward, individual checks and phase timestamps |

Harbor's installed pi adapter places the client in the task environment. Here the client runs in a separate bubblewrap namespace with the immutable Node closure, staged dependencies, empty working directory and private session log. A private Unix socket carries model requests and tool operations. The agent-controlled shell has access only to the disposable task environment. Commands run as the Worker task user under the same descendant cleanup. The two environments share neither a mount nor a network. Pi reads text files remotely, and its native edit tool computes replacements in the controller. Shell output arrives on command completion. Task-local extension discovery is disabled. [Upstream pi remote-operations example](https://github.com/earendil-works/pi/blob/main/packages/coding-agent/examples/extensions/ssh.ts) · [Harbor pi adapter](https://github.com/harbor-framework/harbor/blob/main/src/harbor/agents/installed/pi.py)
