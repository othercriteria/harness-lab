# Analyze payments with DABstep

Can Worker turn business definitions into an auditable calculation? In [Adyen’s DABstep](https://huggingface.co/datasets/adyen/DABstep), the agent reads shared files and delivers one short answer. The method matters even when that answer is a country code.

## Try a public development question

Start with the [Harbor setup requirements](README.md#set-up-a-task-by-name). Use a fresh panel root.

```sh
uv sync --locked
example="$PWD/examples/harbor-terminus"
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-dabstep"
poe harbor-setup "$HARBOR_SMOKE_ROOT" dabstep-5 dabstep-49 dabstep-1305
```

Setup caches [the seven context files](https://huggingface.co/datasets/adyen/DABstep/tree/6d9454869365da5aaf409b1c75b3dd34f471bc56/data/context) once per panel. The [overlay](dabstep.py) checks the original Dockerfile and each data digest, pins the Ubuntu image and [pandas wheels](dabstep-linux-amd64.txt), and keeps grading files in a separate verifier image. Both environments run offline. Only `/app/answer.txt` crosses the boundary. The upstream oracle writes the expected value directly. Its pass tests transfer and scoring. Independent calculation requires the documentation and data.

Use this as the last command of the [guarded launch](README.md#run-one-warm-attempt-per-task) on the reference workstation. Increase the outer timeouts to cover all three tasks, each with 1,800 s for the agent and 600 s for verification, plus startup and cleanup. Omit both additional tasks to run just the first question.

```sh
"$py" "$example/pair.py" "$HARBOR_SMOKE_ROOT" "$label" dabstep-5 worker \
  --profile muse-glimmer-15-int4-b13494-32k-low-dflash7 --seed 47503 \
  --also-worker-task dabstep-49 --also-worker-task dabstep-1305
```

## Interpret the evidence

The published Harbor set contains 450 default tasks. Six IDs also appear in Adyen’s ten public development questions. We took the first two easy and first hard matches in development-file order. Those three default IDs are now development data here. Assume training exposure. See the [Harbor adapter](https://github.com/harbor-framework/harbor/tree/main/adapters/dabstep) for how it derives answers from public submissions.

Review the raw file, the method in the trace and the upstream reward separately. The verifier takes only the first line, normalizes it with `xargs` and permits fuzzy matches. On question 49 it accepts the country code alone even though the brief requires a choice letter too. For 1305, check the merchant category against the annex and look at how unrestricted fee rules enter the average. Six decimals of output do not guarantee six decimals of agreement with the key.

The [DABstep data and scorer](https://huggingface.co/datasets/adyen/DABstep) are credited to Alexander David Egg, Martin Iglesias Goyanes, Andreu Mora, Friso H. Kingma, Thomas Wolf and Leandro Von Werra under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The Lab downloads them separately and keeps the package grader unchanged.

## Three development trials

[Worker with Glimmer 1.5 low](../../results/harbor-dabstep-dev.json) submitted all three answers in one guarded panel lasting 107.7 s. All nine CPU controls had the expected results. Before the panel an independent reviewer used only the public questions and data to write three calculations. We sealed them, redirected their answer paths to temporary storage in isolated containers and verified all three outputs separately. Each passed the package scorer.

| Question | Agent | Verifier | Reward | What the trace showed |
| --- | ---: | ---: | ---: | --- |
| 5, issuing country | 7.7 s | 6.2 s | 1 | Counted all transaction rows by issuing country. |
| 49, fraud | 14.2 s | 6.1 s | 1 | Recovered from a failed script, used the manual’s volume ratio and included the required choice letter. Ranking by raw dispute counts would have chosen a different country. |
| 1305, average fee | 21.1 s | 6.1 s | 0 | Applied an empty-list rule to only one of two filters. |

The last handoff identified the assumption that empty lists impose no restriction. The code accepted an empty account-type list but required explicit membership in the merchant-category list. Under the stated assumption, that omitted 24 of 46 matching rules. Recomputing the mean with both conditions applied consistently matched the public key to six decimal places. The handoff cited a real calculation. Comparing that calculation with the stated rule revealed the error.
