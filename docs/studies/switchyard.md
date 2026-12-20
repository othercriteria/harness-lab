# Can a local Worker follow a diagram?

All five recipes recovered all 12 arrows and delivered working code on every Switchyard trial, **11 of 11 with diagrams and 11 of 11 with tables**. The smaller status board produced the only wrong implementation. Keep both tasks. Switchyard tests following paths and managing history, while the board requires translating symbols back to names and reordering them. Neither establishes a general ranking of vision models.

## What changed between arms

[Switchyard](../ladder.md#trace-the-switchyard) has two six-station maps. The same station can have different successors under red and blue. In one arm Worker sees a [PNG](../../tasks/switchyard-visual/public/routes.png) by calling `view_image`. In the other it can read a [table](../../tasks/switchyard-text/public/routes.txt). The starter, public cases, private tests, external checks and clock are identical. The two prompts differ in how they describe the source. The image arm also loads a projector and adds the image tool.

Two independent readers saw one public arm apiece. They agreed on all arrows and on the history semantics. Both sealed first solutions passed in isolation. Both graders rejected the unchanged starter, an implementation tailored to the public cases, a wrong red arrow from C and an implementation that ignored history clears. The wrong arrow caused one of the 12 direct probes to fail. The broken clear passed all 12 direct probes and failed on longer routes.

## Results

Values are ready-model seconds in seed order. The two acceptance columns count reviewed handoffs with correct artifacts and clean finishes across both arms of each task.

| Recipe | Switchyard PNG | Switchyard text | Accepted | Board PNG | Board text | Accepted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Glimmer 1.5 | 11.78, 12.87, 14.45 | 14.10, 17.72, 11.42 | 6 of 6 | 17.08, 10.78, 13.65 | 9.56, 12.86, 9.93 | 6 of 6 (prior) |
| Swift Inkling | 16.44, 14.61 | 12.25, 13.36 | 4 of 4 | 10.56 | 8.97 | 0 of 2 |
| DaisyRose | 89.50, 71.48 | 30.36, 35.11 | 4 of 4 | 43.32 | 21.25 | 2 of 2 |
| Inkling 2 Mini | 24.17, 29.14 | 15.24, 28.78 | 4 of 4 | 13.66 | 11.89 | 2 of 2 |
| Qwen4 | 38.84, 53.01 | 14.89, 28.17 | 4 of 4 | 14.09 | 13.22 | 0 of 2 |

All 30 new trials finished cleanly within budget without intervention. Of these, 29 passed both graders and 26 also cleared scope and evidence review. Times run from dispatch on a ready server through independent verification. Each arm started a separate server, warmed just the public initial prompt and ran in fresh workspaces. For each pair we ran PNG first and text second. Server load, warmup, cleanup and handoff review are separate. The [receipts](../../results/switchyard-vision.json) retain timings, fixtures, profile names, tool use, checks and review per trial. All runs had a 32,768-token context window. No retries replaced scored failures.

We used seeds `43111` and `43112` on Switchyard, plus `43113` for Glimmer. The shorter [status board](../ladder.md#read-a-status-board) used `43101` for each additional recipe. Glimmer’s board results come from the [earlier panel](../../results/status-board-431.json). Repeating a seed number does not hold generation or timing fixed across recipes. Both tasks are exposed development fixtures. Each has just one diagram.

## What the traces show

**A correct description can still lead to a wrong patch.** In the Qwen4 board run, the model correctly reported that the bottom row started with a diamond and ended with a circle. It put offline first and paused last in both code and its own test. The legend requires the opposite. Three independent selections failed. The text run passed both graders but added `tests/test_extra.py` outside the requested `board.py` scope. Qwen4 disclosed the addition. We counted neither board submission as fully accepted.

We later [checked file scope](../ladder.md#check-which-files-changed) on all 36 saved submissions from this study and the original status board pilot. Only that Qwen4 text submission crossed the boundary. In an isolated replay, both the original submission and its `board.py` edit alone passed both graders. Removing the extra test changed the scope decision from fail to pass. The original scores and patches remain unchanged.

**A failed check can be useful.** Six successful Switchyard runs had 12 tool results containing `AssertionError`. These include both Glimmer text runs at the shared seeds and all four Qwen4 runs. In one diagram run, Qwen4 correctly implemented `walk("A", "rb|u")` but expected `ADDD` in its check. It traced A → E → C, kept C through the clear and empty undo, reran with `AECCC` and reported the correction. In a text run it also repaired a real bug where an empty undo produced no character. Counting assertion errors alone would conflate these cases.

**Evidence quality.** Swift's two board patches passed both graders. Its cited manual checks used repeated states with different labels. They support stable ordering, but leave the identical-entry case untested. We recorded both handoffs as qualified because they cited these observations for duplicate retention. The independent tests exercised identical duplicates.

**Timing.** DaisyRose ran all 66 layers on the GPU with text and 60 with the projector. On Switchyard it generated 7,121 tokens from the diagrams versus 5,177 from the table. The backend logged 466 ms for the two image decodes combined. The difference in total times includes both extra generation and changed placement.

**Pixel use.** In the new panel each PNG trial used one successful view. Those 15 views stayed attached across 63 requests. Server logs show 15 image decodes, counting each multi-batch image once. Median context preparation on those requests was 30 ms. That includes token counting and other preparation. All 181 prompt counts matched backend usage, and every first scored call reused part of the warmed prefix. This is a useful test of retaining one view. It leaves the cost of replacing or revisiting images open.

## Reproduce a comparison

Follow the [ladder setup](../ladder.md#read-a-status-board) and provision the target, draft if required, and [matching projector](../../configs/projectors.json). The image protocol selects the projector. The text protocol leaves it unloaded. These are the [server registry](../../configs/servers.json) names for the two arms.

| Model | Profile |
| --- | --- |
| Glimmer 1.5 | `muse-glimmer-15-int4-b13494-32k-high-dflash7` |
| Swift Inkling | `swift-inkling-iq4nl-b13171-32k-dspark-n7` |
| DaisyRose | `daisyrose-27b-q4kxl-32k-medium-b13171-mtp2` |
| Inkling 2 Mini | `inkling-iq4nl-b13171-32k-dspark-n7-fit3072` |
| Qwen4 | `qwen4-35b-iq4xs-32k-low-mtp2-cpu8` |

```sh
profile=swift-inkling-iq4nl-b13171-32k-dspark-n7
for arm in visual text; do
  python scripts/lab.py pilot --profile "$profile" --warm-current-prefix \
    --tasks "switchyard-$arm" --protocol "switchyard-$arm-120-v1" \
    --seeds 43111 43112 --weight-verification metadata \
    --output "$LOCAL_HARNESS_ROOT/runs/switchyard-$arm-$profile-example" || break
done
```

The reference 24 GiB desktop had about 19 GiB available at backend startup. Stock Inkling ran out of GPU memory during an unscored color probe with its usual 1,536 MiB fit target. The 3,072 MiB fit target passed. The Harbor Qwen4 placement with six CPU expert layers passed the small probe with little headroom. We chose eight for both scored arms. Both adjusted recipes passed a 720 × 720 red/blue reversal. The other three passed at 320 × 320. All five rejected an invalid PNG before inference. Automatic fitting can change placement with available memory and projector size. Treat the times as observations of these complete recipes.
