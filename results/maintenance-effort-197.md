# First maintenance effort notes

## Footsteps direnv diagnostic, recorded during the work

**Decision pending.** The deliverable was a diagnosis of the noisy activation in Footsteps #5. A hosted Maintainer checked the published revision in disposable directories and reviewed the result. There was one diagnostic attempt, zero local inference runs and zero accepted receiving-repo changes. No patch or PR was sent. Footsteps #30 already had a PR under review and was excluded at intake. [Footsteps #5](https://github.com/othercriteria/footsteps/issues/5) · [Source revision](https://github.com/othercriteria/footsteps/tree/604720e72f3e3d60f728049c661d92b1a366e576)

| UTC on 2026-12-07 | Activity | Resource and scope |
| --- | --- | --- |
| 13:46:57–13:47:58 | Read the candidate issues, existing workflow, and shell inputs | 61 s mixed hosted interval, also used to file the Lab onboarding ticket. The initial tracker scan preceded the first marker. Its time and the split are unknown. |
| 13:47:58–13:48:34 | Prepare two disposable checkouts and the activation probe | 36 s hosted interval, including setup for this comparison |
| 13:48:34–13:48:53 | Run the eight activations | About 19 s unattended wall time. The Maintainer also worked on the Lab during this interval. |
| 13:49:07–13:49:18 | Check shell readiness, error visibility, and whether the diff was printed | 11 s hosted interval. An initial prefix match missed the colored diff line; inspection of the saved stderr corrected it. |
| 13:49:18–13:49:28 | Write the short effort note | 10 s hosted wall interval. Additional time for the individual clock marks was unmeasured. Designing the reusable form and writing this report are one-time Lab work. |

**Accounting.** The observed intake-to-diagnosis window was 141 s. The two separately attributed hosted preparation and review blocks total 47 s; the mixed 61 s block cannot be allocated exactly. Human attention was unobserved. Local GPU occupancy was zero. Time to a receiving decision and human minutes per accepted change are unavailable. A shorter form would record just the phase switches, evidence and decision. The first note took 10 s to write against an 11 s review, enough to favor a single close-out note for very small assignments.

**Latency bound from the existing timestamps.** Holding the 19 s serial probe fixed leaves at most 122 s of the 141 s diagnosis window that instant human responses could possibly remove. That deliberately loose ceiling includes hosted preparation and review. The record identifies no explicit wait for a human decision during that window. Human attention during parallel activity is unknown, and the receiver had yet to decide.

**What the recipient can use.** With direnv 2.38.2 and the same installed nix-direnv library, a user-level `direnv.toml` containing `[global]` and `hide_env_diff = true` removed the export summary while retaining the readiness messages and Nix error. This setting applies across that user’s projects. The repository’s two-line `.envrc` and lockfile stayed intact. Each condition began with a separate empty direnv data/config directory and checkout cache, sharing the workstation Nix store. Both had fallback disabled. We invoked `direnv export json` in a fresh environment at each step, kept stdout private and inspected the returned shell marker. The changed flake had only an appended comment. The broken flake then had a syntax error.

| Activation | Ordinary stderr lines | Hide diff | Shell state in both conditions |
| --- | ---: | ---: | --- |
| First activation | 11 | 10 | Ready |
| Cached re-entry | 5 | 4 | Ready, cached dev shell |
| Changed flake | 7 | 6 | Ready, cache refreshed |
| Broken flake | 11 | 10 | Nix error visible, no shell marker |

A successful cached activation went from 1,134 to 213 stderr bytes on these two paths. Path lengths differ slightly. All eight export commands exited zero, including the two broken cases, so exit status alone would have given a misleading diagnosis. The run provides a documented user option; it leaves Footsteps’ project-local logging choice and acceptance open.

## Rejections and fallback, reconstructed from existing receipts

- **Two failed local attempts on one external ticket.** In the recorded Footsteps #28 comparison, Inkling and Qwen took 242.705 and 423.011 ready-model seconds. Their recorded dispatch times total 709.611 s. Both proposals were rejected. That cohort delivered zero accepted changes. Exact GPU lease time and human review minutes are missing. The dispatch total remains useful without converting it into either of those clocks. [Original per-job measurements](footsteps-inkling-qwen-transfer-001.json)
- **Rejected Worker followed by an accepted direct change.** On Lab #14, the Worker ran for 85.05 s and dispatch through cleanup took 110.72 s. The Maintainer had separately prepared a direct implementation before seeing the Worker output and used it after rejection. The recorded hosted phase intervals, excluding the explicitly unrelated/wait block, sum to 248.41 s for one landed change, or 4.14 hosted interval minutes per landed change in this one-ticket window. This includes the losing proposal’s review and the direct fallback. Initial issue lookup, publication, and later CI monitoring are outside the recorded window. Human attention and its rate remain unknown. [Exact phase breakdown](worker-trial-label-effort-001.json)

These three records cover different workflows and observation boundaries. Only the Footsteps #5 note was prospective under this pilot. For the recurring external series, begin at first intake, derive bounds from existing timestamps, and ask for an effort estimate where the remaining uncertainty matters. [Reusable form and cohort calculation](../docs/maintenance-effort.md)
