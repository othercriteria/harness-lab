# Two ways to split a dataset

The [Terminal-Bench task](https://github.com/harbor-framework/terminal-bench-2-1/tree/12b7565679ce5006230b820666353673a133db93/tasks/reshard-c4-data)
asks for two Python scripts. Pack a directory into files no larger than
15 MB, with no more than 30 entries in each directory. Then restore
the original files in place.

| Worker | Agent | Verifier | Requests | Output tokens | Upstream reward | Exact public replay |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Glimmer 1.5 low | 77.1 s | 50.8 s | 14 | 6,825 | 1 | Pass |
| Agnes 3.1 Flash low | 1,090.3 s | 97.8 s | 143 | 93,087 | 0 | Fail |

Both had a 3,600 s agent clock, 32K context, seed 58212 and a separate
fresh verifier. The model was already warm. This was the first Lab
panel on this task. Assume possible training exposure. The
[receipts](../../results/agnes-flash.json) identify the deployments,
files and timings. One attempt per deployment tells us little about
repeatability.

## Why was Glimmer so quick?

It kept a map from each original file to a list of pieces. A tree of
numbered directories limited the number of entries. It could write
the pieces directly without ever creating a large temporary archive.

The cited checks support the submission. Tool 14 exercised nested
directories, an empty file and a 40 MB file. Tool 15 packed the sample
into 9,899 files and compared the restored tree recursively. Our
separate replay saw at most 29 entries per directory and a largest file
of 973,485 bytes. The sample alone would have been a poor test of
splitting large files.

The submission acknowledged a limit on the size of the map. It also
left redundant bookkeeping and an empty loop in the script. For a
maintained project we would ask for cleanup and review the handling
of pre-existing output paths.

## How did Agnes spend 18 minutes?

Agnes developed a tar and gzip solution. It wrote tests for an empty input
and a synthetic tree. The second test also checked symlinks and exact
nanosecond timestamps. After finding small differences in restored file
times, it spent several checkpoints investigating tar metadata and
implementing its own timestamp fields. Both tests passed at tool 86.

Tool 87 tried the supplied sample. A temporary archive hit the container's
64 MiB per-file limit. The submitted files had to be small, but this limit
also applied to intermediate files. Agnes took the streaming approach and
never got the scripts working again before exhausting 12 resets.

The upstream verifier reported a gzip error. Three small probes in fresh
containers made the failure more concrete.

* A write of `wxyz` starting two bytes before the part boundary restored
  as `wxwx`. The writer reduced the remaining count without advancing
  the slice offset.
* A request for one byte from two three-byte parts returned all three
  bytes of the first part. The next call returned no data. The reader
  treated the first file's end as the end of the entire stream.
* A successful compression of a tiny input removed a pre-existing
  sibling directory named `.output.reshard.tmp`, including an unrelated
  marker. A good round trip on clean paths would have missed that.

The first reset also revealed that the starting dataset already exceeded
the [snapshot bounds](https://github.com/othercriteria/harness-lab/issues/602).
The recovery message reported that comparison was unavailable. It could
still carry recent edits and check records.

For subsequent tasks Worker describes the shell's file size limit in
the initial instructions. Neither attempt here saw that change.

## What the verifier can tell us

Harbor starts a fresh verifier with the two scripts, `pyproject.toml` and
`uv.lock` if present. The task asks for a uv project. The upstream test
runs `uv sync` but continues on failure. Its own solution supplied just
the scripts and scored 1. The grader also strips surrounding whitespace
before hashing and uses 15 MiB for the size limit. Treat a positive
reward as evidence about that workflow.

We kept the upstream Python assertions intact. The Lab added a sentence
about offline transfer to the brief and replaced the verifier's `uvx`
bootstrap with the same pinned test packages. At build time only the
verifier receives [C4 shard 9](https://huggingface.co/datasets/allenai/c4/tree/1588ec454efa1a09f29cd18ddd04fe05fc8653a2/en)
by checksum. The task image supplies sample shard 0. Both runtime
containers have networking disabled.

The untouched workspace and the scripted Worker control earned 0. A
separate public-brief reviewer wrote a sealed solution before seeing
sample bytes or grader feedback. It passed the upstream verifier on
9,898 held-out files and an additional byte comparison on the public
sample. For a trusted local trial directory, run that diagnostic with

```bash
bash examples/harbor-terminus/check_c4.sh "$HARBOR_SMOKE_ROOT/trials/$trial"
```

This copies the submission into a temporary directory in a fresh
unprivileged container, runs uv and checks the packed tree and restored
sample. It needs a project file and compares bytes without stripping
whitespace. It exercises a different directory layout from the upstream
grader. It cannot rule out a program consulting the public input during
restoration.

## What the controls found

Changing ownership of every sample file before dispatch cost 137 s in
the first Worker rehearsal. The new setup left those already readable
inputs alone and changed ownership of the working directory. Both
subsequent setup times were under a second.

The first two rehearsals transferred the expected marker but failed
the post-reset shell check. With host `umask 077`, Docker preserved
private permissions on history files owned by root in the container.
The final rehearsal passed after we fixed permissions on the container
copy. We also publish check records the same way as drafts. Private
host files retain their original modes.
