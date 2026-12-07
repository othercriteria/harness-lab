# Count the cost of receiving a change

Start a note when you take a ticket, before choosing files, writing a brief, or opening a candidate patch. A ticket is the unit of delivery. Keep its retries, rejected proposals and direct fallback in the same note. Use the same form for Worker, Aider, a human, or a hosted agent. The note can live beside the job or in an existing issue draft.

## A note to copy

```text
Ticket, source revision, intended deliverable:
Intake time (UTC), starting familiarity, workflow:
At a change of activity: start–end | actor or resource | activity | one-time or recurring
Attempt / job / revision / evidence:
Receiver decision and time: pending / rejected / accepted / accepted with repairs
What landed, who repaired it, and any remaining uncertainty:
Time spent keeping this note; estimates, missing clocks and overlaps:
```

Write down a time when you switch between preparing, supervising or answering a question, reviewing, repairing, and applying. A start and end for a block is enough. If the role changes, name the actor. For example, “10:12–10:14 human reviewed diff; 10:14–10:19 hosted agent repaired test; 10:15–10:18 build ran unattended.” One-time setup includes preparing a reusable checker. Time spent choosing inputs and running that checker on today's patch belongs to this ticket. If an interval mixes unrelated work, leave the split unknown or report a bound.

| Resource | What to record |
| --- | --- |
| Human attention | Active minutes, including brief preparation, review, corrections and application. Each person counts their overlapping activities once. Mark a recollection as estimated. A silent user or missing stopwatch leaves attention unknown. |
| Hosted assistance | Record the intervention, elapsed working interval if known, and whether it figured into the delivery decision. Hosted time and human supervision can overlap. A chat turn timestamp alone does not measure either person's attention or inference time. |
| Local GPU | Use the interval during which the job held the inference slot when measured. Record queue, model load and ready-model time separately where available. Worker job `state.json` provides `dispatch_seconds`; trial `summary.json` provides `task_wall_seconds`. Both include other work. Label a dispatch-based estimate as a proxy. A CPU-only job uses zero local inference time. |
| Unattended checks and calendar | Record build or VM intervals and any overlap with other work. Measure end-to-end elapsed time from intake to the receiving decision, or to the last observed milestone for pending work. Adding resource clocks usually double-counts part of that interval. |

For a batch, give the number of distinct tickets, attempts, local proposals accepted, changes accepted after repair or direct fallback, and pending decisions. Count each accepted change once. For **human minutes per accepted change**, sum human attention across *all* tickets in the declared cohort, including failures, and divide by accepted changes. For example, a five-minute rejection followed by a fifteen-minute accepted ticket costs twenty human minutes per accepted change. With zero acceptances report the time and zero deliveries. With missing human intervals report the known subtotal and coverage; the complete rate is unknown. Keep one-time setup visible so the next operator can price a repeat. Report note-taking overhead alongside the result.

[First prospective note and archived examples](../results/maintenance-effort-197.md) · [Original in-repo effort study](https://github.com/othercriteria/harness-lab/issues/17) · [External workflow pilot](https://github.com/othercriteria/harness-lab/issues/200)
