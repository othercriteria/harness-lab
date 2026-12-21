# Execution boundaries

The outer runner packages a selected source snapshot and an explicit set of writable paths. It keeps the model API client on the host. Worker commands run in disposable Bubblewrap namespaces with an allowlisted Nix tool closure. Systemd scopes bound resource use and the runner verifies cleanup. Submitted code is tested in a separate evaluator with private checks. The application step verifies the reviewed artifact and checks all supplied inputs for stale bytes before writing.

The [AnTT proof pilots](../examples/antt-guest/README.md) add a separate boundary. The exact virtual command `antt check` sends only a reconstructed module to a fresh, diskless KVM guest. The host owns QEMU and opens KVM. Worker receives no device or host mount. The Verifier boots another guest and cross-checks the grant expressions in a separate Bubblewrap evaluator. No other tasks or delegated packages enable this command.

The portable examples inspect historical evidence and exercise the policy on CPU. Live execution requires a configured host on which the outer runner can create the namespaces and scopes, monitor them and reach the local inference backend. Keep private credentials, the evaluator and the model endpoint outside the Worker workspace. Local test success alone establishes neither containment on a new machine nor acceptance of a handoff. [Sandbox implementation](../harness_lab/runtime/sandbox.py) · [Package application](../harness_lab/delegation/apply.py) · [Operator guide](operations.md)

Before granting the outer runner live workstation access, you can reproduce a recorded decision under an operator-controlled read-only mount and private network namespace. The walkthrough includes a host-observed positive and negative control for each restriction. [Restricted CPU replay](../examples/replaying-worker-trace/restricted.md)

A receiver can also choose [static review](delegate-preparation.md#limit-a-review-to-supplied-evidence). Delegate narrows the model’s actions before dispatch to text reads, a shape-checked answer and a terminal handoff. The normal isolated writer and independent Verifier still run. This protects against execution of supplied code through reviewer tools. It does not make model advice trustworthy.

For a live job, follow the operator from registration through reviewed application on a dedicated host. The inventory includes the inference backend, administrative sockets, the denied TCP probe and independent cleanup observations. [Dedicated GPU authority](dedicated-worker-authority.md)

For first-run commands, consult the [command-access inventory](command-access.md). For completed jobs, follow the [measured disclosure path](review-disclosure.md) through the evidence store, loopback Observatory and receiving agent.

## When Worker tries to write a scratch file

`write_file` only writes workspace files. If it refuses a `/tmp/` destination and Worker still has a shell call available, the rejection names a read-only copy of the submitted content, such as `/drafts/d0004`. Worker can use Bash to inspect it or copy it to a destination it chooses. The failed write leaves the requested path alone. A copy follows normal shell permissions, scratch lifetime and submission rules.

Each reference is limited to one attempt and one file of at most 32,768 UTF-8 bytes. The outer trace retains the rejected request. Native commands get individual read-only mounts after identity and digest checks. Harbor receives the bytes on stdin in a root-owned directory. No draft mount goes to static review or the separate evaluator. If Worker copies a draft into a submitted file, the usual verification and write policy apply. [Recovery experiment](studies/maintainer-requests.md#can-worker-recover-a-rejected-draft-immediately)

## When Worker reads an image

On the [board](ladder.md#read-a-status-board) and [switchyard](ladder.md#trace-the-switchyard) rungs, `view_image` is an adapter read. The outer runner walks directory descriptors without following symlinks, reads a bounded regular file and sends the bytes to a [separate Bubblewrap decoder](../harness_lab/runtime/ladder_images.py). The helper runs inside the campaign memory scope with its own resource limits. It mounts its script and the pinned Python and Pillow closure read-only. It has no access to the workspace, evaluator or inference endpoint. A read receipt means no Worker command ran. The trusted adapter still launched the decoder.

The host checks the source hash, byte count, dimensions and RGB length, then encodes a new PNG without source metadata. The local backend and the browser may decode that normalized image. Treat snapshots, shell output and model descriptions as private. A reset drops the attachment from the live conversation and leaves historical evidence in the attempt directory. Delegated jobs have no image tool.

## How Worker mounts its tools

The default Nix development shell builds two immutable projections of the pinned Python toolchain. A new Worker runtime checks each configured projection against the closure of the tools it actually resolved. For an exact match, one read-only mount supplies the store directories for each command. The Hypothesis projection is eligible only for tools with the test library enabled. Graders and behavioral checks use the base toolchain. A different closure, including one with Node, keeps the individual read-only mounts. A matching inventory with different file contents, symlink targets or checked metadata fails validation.

The shell exports `HARNESS_LAB_WORKER_RUNTIME_STORE` and `HARNESS_LAB_WORKER_HYPOTHESIS_STORE`. Clear both for a per-member control. The projections are built once per derivation and take store space. Runtime validation is paid once per runtime instance. The store root's ownership and mode, inode identities, link counts and mount table can differ between layouts. Each command still starts in a fresh namespace and scope. [Setup costs and replay measurements](../examples/worker-default-comparison/overhead.md#replaying-the-short-git-work)
