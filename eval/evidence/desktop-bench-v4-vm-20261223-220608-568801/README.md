# hrns desktop text v4 · background · offline · vm · 2026-12-23T13:06:37.866421+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1288.317 | 1417.621 | 1860.848 | — | 4429.352 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 497.219 | 589.964 | 987.516 | — | 3297.073 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 676.547 | 689.735 | 824.893 | — | 5793.79 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 664.901 | 676.807 | 828.266 | — | 6008.759 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 478.459 | 518.891 | 877.769 | — | 1390.484 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 526.218 | 559.96 | 812.907 | — | 1311.293 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 470.525 | 508.665 | 741.719 | — | 3511.083 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 497.892 | 540.405 | 767.909 | — | 3446.834 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 415.543 | 426.883 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 440.892 | 451.759 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
