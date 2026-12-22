# Use Harness Lab from a receiving flake

On x86-64 Linux with Nix flakes enabled, you can prepare a Worker assignment without a Lab clone. The [example flake](flake.nix) takes the Lab source, operator shell and runtime packages from one public revision. The receiving repository keeps its own Git history and chooses when to update that pin.

## Rehearse on CPU

Save [flake.nix](flake.nix) in an empty directory outside any Git checkout and run the following from there. If you already have a host flake, try the standalone example first. Keep private inputs and run data outside the flake directory since Nix can copy its contents into the store.

```sh
nix flake lock
umask 077
scratch=$(mktemp -d)
export LOCAL_HARNESS_ROOT="$scratch/state"
export BIG_MODELS_ROOT="$scratch/models"
export LOCAL_HARNESS_HOST_PROFILE=cpu
mkdir "$LOCAL_HARNESS_ROOT" "$BIG_MODELS_ROOT"
nix develop .#lab
```

Inside the shell, use the **read-only** source that Nix fetched. The shell stays in the consumer directory. The doctor checks an existing experiment directory, so we created one explicitly.

```sh
python3 -BS "$HARNESS_LAB_SOURCE/scripts/lab.py" doctor --require-access
assignment="$LOCAL_HARNESS_ROOT/example"
python3 -S "$HARNESS_LAB_SOURCE/examples/preparing-worker-package/prepare.py" "$assignment"
cat "$assignment/task.md"
```

Expect `OK nix_daemon`, `OK storage_mount`, snapshot `b1b9242a…` and public contract `ac5fc85e…`. This is enough to [prepare an assignment from your own Git checkout](../../docs/receiving-repository.md#prepare-the-first-assignment). Use `$HARNESS_LAB_SOURCE` as the Lab root and write outputs elsewhere. You can stop here without installing Python packages, building the CUDA servers or opening a GPU session.

## Set up a writable operator copy

Setup runs `uv sync --locked` in the Lab project and registration checks that project's `.venv`. For this rehearsal, keep using the temporary store. For real work, start over with [persistent private directories](../../docs/operations.md#choose-the-operator-directories) before entering the shell. Review [what setup can download](../../docs/command-access.md).

Run this once per source in the shell above. The final `mkdir` guards against copying over an existing installation.

```sh
lab_dir="$LOCAL_HARNESS_ROOT/operators/${HARNESS_LAB_SOURCE##*/}"
mkdir -p "$LOCAL_HARNESS_ROOT/operators" &&
  mkdir "$lab_dir" &&
  cp -R "$HARNESS_LAB_SOURCE/." "$lab_dir/" &&
  chmod u+w "$lab_dir" &&
  cd "$lab_dir" &&
  python scripts/lab.py setup &&
  python scripts/lab.py doctor --probe-write --require-access
```

Check for `OK bulk_write`. From that directory, register the example on CPU.

```sh
.venv/bin/python scripts/delegate_job.py register "$assignment/spec.json" \
  --source-project "$assignment/source/public"
```

Registration returns a package ID. No job has been submitted. On later visits enter the same pinned shell and `cd "$LOCAL_HARNESS_ROOT/operators/${HARNESS_LAB_SOURCE##*/}"`. Keep that copy and its environment while packages depend on it. Use a fresh copy on upgrade. For live work, follow the [host checks](../../docs/operations.md#select-a-host-profile) and [dispatch procedure](../../docs/receiving-repository.md#dispatch-on-a-configured-workstation). The flake supplies no weights or GPU lease.

## Integrate with a host

Take this input and the outputs you need from [the example](flake.nix). Keep the Lab's own locked nixpkgs input because the recipes and image reader name absolute store paths. Making that input follow a different host pin can change those paths. Commit the receiving flake and lockfile together.

```nix
inputs.lab.url = "github:othercriteria/harness-lab/9360e79768a91c55ee372ae3d6a1c57cb86b6029";
```

For a standalone installation, return to the directory containing the example flake. Keep the output link in a persistent location to protect the packages from garbage collection.

```sh
nix build .#lab --out-link lab-tools
ls -l lab-tools/
```

At this pin the link contains six entries. Three are llama.cpp servers for Inkling, Qwen4 and Nano. The others are the ladder image decoder and two Worker runtime stores. The link keeps identically named executables in separate directories. For a single output, use e.g. `nix build github:othercriteria/harness-lab/9360e79768a91c55ee372ae3d6a1c57cb86b6029#nano-llama-server`.

On NixOS you can instead retain the same six paths with each system generation. Include this module in the host's `nixosSystem` modules list where the flake input `lab` is in scope.

```nix
{ system.extraDependencies = builtins.attrValues lab.packages.x86_64-linux; }
```

This keeps the packages out of the system command search path. Keep the operator shell output separately for `nix develop .#lab`. At this revision the Lab exports named packages and a default dev shell. The receiving host owns any launcher, NixOS module and service policy.
