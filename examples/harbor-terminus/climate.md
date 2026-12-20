# What changes when nine runs all pass?

[Modernize a scientific stack](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/modernize-scientific-stack) asks for a Python 3 replacement for a legacy climate script. The new script must use pandas to read a UTF-8 CSV and print two station means. The task also requires a dependency declaration.

**All nine runs finished cleanly and earned 1.** All nine programs also computed both means correctly after we changed the data and the working directory. The fastest agent phase took 6.6 s and the slowest took 64.0 s. On this small job, the verifier alone could take as long as the agent.

| Model | Worker | pi | Terminus-2 | Output on changed data |
| --- | ---: | ---: | ---: | --- |
| Swift-Inkling | 11.9 s | 6.6 s | — | Two station lines |
| Inkling 2 Mini | 12.9 s | 15.8 s | — | Station lines and status messages |
| Glimmer 1.5 | 22.5 s | 27.9 s | 36.9 s | Two station lines |
| DaisyRose 27B | 64.0 s | 24.8 s | — | Station lines and status messages |

Cells show agent time. Each run used a fresh backend with warmup and a separate verifier (6.7–7.1 s). For Swift with pi, Harbor took 20.6 s and dispatch through client exit took 30.5 s. The task specifies the station line format and leaves room for different readings about extra messages. We recorded the difference without deducting points.

Swift with pi used two Bash calls. It inspected the starter, then wrote both files and ran the script in a single call. With Worker, Swift wrote the files separately and ended with a structured handoff. DaisyRose exercised Worker's `read_file` adapter twice in one response, then used two `run_checks` calls. Across these four Worker attempts, only DaisyRose chose `read_file`. All four submitted without a context reset.

These are single attempts on an exposed development task with seed 52801 requested. Assume training exposure. The runners have different prompts, tools and accounting. Terminus-2 sampling evidence comes from configuration and backend logs. [Profiles, clocks, tool sequences, controls and results](../../results/harbor-climate.json)

## What the checks established

The upstream verifier checks the sample means and the presence of a dependency file. All nine solutions supplied `requirements.txt` with the requested packages and version constraints. We inspected those declarations and ran against a pinned stack. We did not install nine fresh environments from the submissions. Harbor marked the unused alternative `pyproject.toml` as a failed copy, including for the upstream solution. [Issue #528](https://github.com/othercriteria/harness-lab/issues/528)

The [extra check](audit_climate.py) interleaves the stations, gives them different sample counts and uses non-ASCII names. The new means are 12.5 °C and −1.3 °C. It runs the script from both `/app` and `/tmp` and checks the two lines in either order. Both the upstream reference and an independent blind submission passed the upstream and stricter checks. The blind reviewer treated plotting and anomaly analysis in the old program as outside the requested port.

To repeat the preparation, follow the [Harbor guide](README.md) with `poe harbor-setup "$HARBOR_SMOKE_ROOT" modernize-scientific-stack`. The agent keeps the original libraries. The verifier uses the original data tree with a separate Python 3.13 scientific stack. Run the extra check only inside a fresh isolated verifier copy after transferring the submitted files. It overwrites the sample CSV there.
