# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T21:57:24.724769+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 3794.971 | 3959.781 | 4182.653 | — | 6741.917 | 6 | 3 | 2 | pass | True | False |
| L6-1 (background) | ja-JP | — | 619.607 | 678.305 | 919.906 | — | 3186.734 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 580.218 | 652.95 | 809.341 | — | 1709.516 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 779.359 | 846.351 | 992.582 | — | 2209.879 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 1301.252 | 1465.955 | 1690.996 | — | 5473.659 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 561.392 | 602.092 | 853.034 | — | 4512.853 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 455.598 | 468.642 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 435.613 | 446.319 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 785.163 | — | — | — | 5123.9 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 805.489 | — | — | — | 5102.078 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 116.075 | — |
| L6-2 | ja-JP | 261.743 | — |
| L6-5 | en-US | — | 367.204 |
| L6-5 | ja-JP | — | 257.001 |
