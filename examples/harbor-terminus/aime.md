# Check short math answers with Harbor

The Lab supports five packages from Harbor’s 60-task `aime/aime` collection. These are development examples. Assume the model may have seen the problems and solutions. Use them to inspect tool choice, checking and handoffs.

## Reproduce the smoke test

Follow the [Harbor setup requirements](README.md#set-up-a-task-by-name). Choose a fresh panel directory. The first command downloads pinned packages and runs the oracle, nop and scripted Worker in separate offline trials for each problem.

```sh
export HARBOR_SMOKE_ROOT="$LOCAL_HARNESS_ROOT/research/my-aime-smoke"
poe harbor-prepare-suite "$HARBOR_SMOKE_ROOT" aime-60 aime-61 aime-62 aime-67 aime-68 --jobs 3
poe harbor-suite "$HARBOR_SMOKE_ROOT" freeze --scope "AIME · five numeric answers" \
  --profile muse-glimmer-15-int4-b13494-32k-low-dflash7 --seed 61201 --group-size 5
poe harbor-suite "$HARBOR_SMOKE_ROOT" check
```

Use the [guarded suite launch](quixbugs.md#freeze-and-run-one-pass) on a host with that recipe installed. A different admitted profile needs its own freeze. Allow for the declared 3,000 s agent and 3,000 s verifier ceilings per task when sizing outer guards. The [answer file overlay](answer_file.py) pins the Ubuntu base, keeps the upstream instructions and tests, and transfers only `/app/answer.txt` into a separate verifier. No extra math packages are installed.

## What the score tells you

The verifier compares the stripped answer to an expected string. It never checks the derivation. Inspect `artifacts/app/answer.txt` alongside `agent/worker/final-handoff.json` and the cited observations. In all five scripted controls the file contained `after`, the reward was correctly zero and the failure message printed the expected value as both expected and received. The upstream grader has a literal in the “Got” field. Keep its score and check the transferred bytes directly.

Glimmer low submitted all five tasks in one pass and earned a valid reward of 1 on each. Each answer also agreed with a first solution sealed independently before scoring. The table reports seconds from Harbor phase timestamps and the whole-trial monotonic timer. Preparation, backend launch and between-trial work are outside the trial clock.

| Package | Agent | Verifier | Trial | What to inspect |
| --- | ---: | ---: | ---: | --- |
| `aime-60` | 5.1 | 4.4 | 14.7 | Recomputed the observations and prediction |
| `aime-61` | 16.4 | 4.3 | 25.8 | Recovered from missing SymPy and NumPy with scalar arithmetic |
| `aime-62` | 7.4 | 4.2 | 16.6 | Enumerated all colorings and checked the identity rotation convention |
| `aime-67` | 13.4 | 4.2 | 22.7 | Distinguished an arbitrary example from a joint feasibility check |
| `aime-68` | 5.9 | 4.4 | 15.4 | Counted losing positions by dynamic programming |

On 61 the cited numerical output supports a close approximation. The exact fraction was an inference. An independent tangent-secant calculation confirmed it. On 67 the first numerical example failed one equation. The handoff acknowledged its limitation and cited a later sign change for a continuous function.

The selection omits `aime/73`. Independent review found that its text allows moving the triangle’s base while preserving the stated circle contacts. The intended construction needs an additional tangency condition. Keep that case separate from unambiguous numeric scoring.
