# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T16:29:44.284507+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 701.244 | 816.539 | 1045.726 | — | 6309.885 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 853.723 | 916.265 | 1146.868 | — | 3363.926 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 577.698 | 592.89 | 763.595 | — | 1614.476 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 559.57 | 577.465 | 725.43 | — | 1676.633 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 905.084 | 1122.128 | 1358.146 | — | 5997.992 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 507.372 | 550.246 | 783.422 | — | 4309.015 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 481.863 | 493.676 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 438.192 | 448.677 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 680.348 | — | — | — | 4871.738 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 643.574 | — | — | — | 5086.531 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 72.45 | — |
| L6-2 | ja-JP | 90.229 | — |
| L6-5 | en-US | — | 260.15 |
| L6-5 | ja-JP | — | 383.803 |
