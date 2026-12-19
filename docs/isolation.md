# Execution boundaries

The outer runner packages a selected source snapshot and an explicit set of writable paths. It keeps the model API client on the host. Worker commands run in disposable Bubblewrap namespaces with an allowlisted Nix tool closure. Systemd scopes bound resource use and the runner verifies cleanup. Submitted code is tested in a separate evaluator with private checks. The application step verifies the reviewed artifact and checks all supplied inputs for stale bytes before writing.

The portable examples inspect historical evidence and exercise the policy on CPU. Live execution requires a configured host on which the outer runner can create the namespaces and scopes, monitor them and reach the local inference backend. Keep private credentials, the evaluator and the model endpoint outside the Worker workspace. Local test success alone establishes neither containment on a new machine nor acceptance of a handoff. [Sandbox implementation](../harness_lab/runtime/sandbox.py) · [Package application](../harness_lab/delegation/apply.py) · [Operator guide](operations.md)

Before granting the outer runner live workstation access, you can reproduce a recorded decision under an operator-controlled read-only mount and private network namespace. The walkthrough includes a host-observed positive and negative control for each restriction. [Restricted CPU replay](../examples/replaying-worker-trace/restricted.md)

A receiver can also choose [static review](delegate-preparation.md#limit-a-review-to-supplied-evidence). Delegate narrows the model’s actions before dispatch to text reads, a shape-checked answer and a terminal handoff. The normal isolated writer and independent Verifier still run. This protects against execution of supplied code through reviewer tools. It does not make model advice trustworthy.

For a live job, follow the operator from registration through reviewed application on a dedicated host. The inventory includes the inference backend, administrative sockets, the denied TCP probe and independent cleanup observations. [Dedicated GPU authority](dedicated-worker-authority.md)

For first-run commands, consult the [command-access inventory](command-access.md). For completed jobs, follow the [measured disclosure path](review-disclosure.md) through the evidence store, loopback Observatory and receiving agent.

## How Worker mounts its tools

The default Nix development shell builds two immutable projections of the pinned Python toolchain. A new Worker runtime checks each configured projection against the closure of the tools it actually resolved. For an exact match, one read-only mount supplies the store directories for each command. The Hypothesis projection is eligible only for tools with the test library enabled. Graders and behavioral checks use the base toolchain. A different closure, including one with Node, keeps the individual read-only mounts. A matching inventory with different file contents, symlink targets or checked metadata fails validation.

The shell exports `HARNESS_LAB_WORKER_RUNTIME_STORE` and `HARNESS_LAB_WORKER_HYPOTHESIS_STORE`. Clear both for a per-member control. The projections are built once per derivation and take store space. Runtime validation is paid once per runtime instance. The store root's ownership and mode, inode identities, link counts and mount table can differ between layouts. Each command still starts in a fresh namespace and scope. [Setup costs and replay measurements](../examples/worker-default-comparison/overhead.md#replaying-the-short-git-work)
