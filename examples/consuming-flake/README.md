# Use Harness Lab from a receiving flake

On x86-64 Linux with Nix flakes enabled, the [example flake](flake.nix) gives you a pinned `harness-lab-operator` without a Lab clone. The operator supplies Python, uv, Bubblewrap and the Worker tools. Your host supplies Nix, storage and any GPU or service policy. You can prepare and register a package on CPU without building CUDA servers.

## Rehearse on CPU

Save [flake.nix](flake.nix) in an empty directory outside any Git checkout. Run these commands there. Keep private inputs and run data outside the flake directory since Nix can copy its contents into the store.

```sh
umask 077
scratch=$(mktemp -d)
export LOCAL_HARNESS_ROOT="$scratch/state"
export BIG_MODELS_ROOT="$scratch/models"
export LOCAL_HARNESS_HOST_PROFILE=cpu
mkdir "$LOCAL_HARNESS_ROOT" "$BIG_MODELS_ROOT"
nix flake lock
nix build .#operator --out-link "$scratch/operator"
op="$scratch/operator/bin/harness-lab-operator"
"$op" python3 -BS scripts/lab.py doctor --require-access
assignment="$scratch/example"
"$op" python3 -S examples/preparing-worker-package/prepare.py "$assignment"
cat "$assignment/task.md"
```

Expect `OK nix_daemon`, `OK storage_mount`, snapshot `b1b9242a…` and public contract `ac5fc85e…`. You can stop here. To register the example, review [what setup downloads](../../docs/command-access.md), then run the following in the same shell.

```sh
"$op" python scripts/lab.py setup
"$op" .venv/bin/python scripts/delegate_job.py register "$assignment/spec.json" \
  --source-project "$assignment/source/public"
"$op" python scripts/lab.py doctor --probe-write --require-access --evidence-inventory
```

Expect a package ID, `OK bulk_write` and one private package. Registration does not launch a job. For your own issue, [prepare the assignment](../../docs/receiving-repository.md#prepare-the-first-assignment) with absolute paths to your receiving checkout, manifest and outputs.

## Where the command runs

The operator enters a private copy of the pinned source under `$LOCAL_HARNESS_ROOT/operators/` before executing the command and its arguments. Invoking `"$op"` alone opens Bash there. Use `"$op" pwd` to locate the installation. `HARNESS_LAB_SOURCE` names the read-only flake source inside the command. The operator sets a private creation mask. The caller owns the experiment directory and must provision it before use. Choose a trusted path with no shared writers.

Concurrent first calls serialize copying and publish the complete directory by rename. Setup is a separate step that creates the project's locked `.venv`. Run it once before registration. Treat the installation as trusted operator code and keep your edits elsewhere. The source marker identifies the installation and does not verify local modifications.

## Integrate with a host

Take the input from [the example](flake.nix). Keep the Lab's own locked nixpkgs input because recipes and the ladder image reader name absolute store paths. Commit the receiver's flake and lockfile together.

```nix
inputs.lab.url = "github:othercriteria/harness-lab/6aa6390c463329050b58b581dc3d36ce99f51556";
```

On NixOS, include this module in your `nixosSystem` modules list where the input `lab` is in scope. A CPU host can omit `system.extraDependencies`. A GPU host retains six other packages outside the command search path, including three servers that install the same executable name.

```nix
let tools = lab.packages.x86_64-linux;
in {
  environment.systemPackages = [ tools.operator ];
  system.extraDependencies = builtins.attrValues (builtins.removeAttrs tools [ "operator" ]);
}
```

Export the [persistent storage roots](../../docs/operations.md#choose-the-operator-directories) and [host profile](../../docs/operations.md#select-a-host-profile) in your own launcher or shell. Call `harness-lab-operator` directly. The host need not inspect dev shell internals. Verify model weights, isolation and the GPU lease separately before [dispatch](../../docs/receiving-repository.md#dispatch-on-a-configured-workstation).

## Upgrade without orphaning old packages

A different operator store path selects a new installation. Set it up separately. Old registrations refer to their original absolute `.venv` and can still need the old Python interpreter and tools in the Nix store. Keep the installation **and** the corresponding NixOS generation or persistent GC roots. A flake lock alone does not retain store paths.

For standalone use, build from the example flake before changing its pin. Choose a new permanent directory per lock. Skip the second build on CPU.

```sh
roots="$LOCAL_HARNESS_ROOT/nix-roots/$(sha256sum flake.lock | cut -d' ' -f1)"
mkdir -p "$roots"
nix build .#operator --out-link "$roots/operator"
nix build .#lab-tools --out-link "$roots/lab-tools"
```

Keep those links in place. Test staging an older job with `harness-lab-operator python3 -BS scripts/delegate_stage.py JOB_ID NEW_DIRECTORY --reviewed` before retiring a previous host generation. If an old environment is missing, restore the original pin and installation at the recorded path. Repointing a frozen package to another runtime invalidates its evidence.
