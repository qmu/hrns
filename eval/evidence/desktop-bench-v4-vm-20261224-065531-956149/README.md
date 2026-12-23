# hrns desktop text v4 · background · offline · vm · 2026-12-23T21:56:02.267676+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3596.671 | 3708.529 | 4098.773 | — | 6575.35 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 583.482 | 661.161 | 1080.092 | — | 3440.212 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 1281.894 | 1296.278 | 1518.996 | — | 6930.742 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 510.189 | 526.739 | 701.661 | — | 5353.588 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 489.689 | 528.314 | 780.357 | — | 1266.546 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 583.536 | 655.048 | 916.889 | — | 1422.503 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 480.702 | 592.741 | 828.196 | — | 3616.483 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 473.42 | 570.597 | 796.729 | — | 3622.166 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 459.864 | 471.539 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 500.603 | 511.78 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
