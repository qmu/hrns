# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T23:04:05.378173+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 854.644 | 1041.204 | 1605.859 | — | 4108.141 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 648.417 | 751.355 | 987.349 | — | 3465.412 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 599.827 | 618.827 | 810.592 | — | 1652.634 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 562.661 | 581.661 | 736.692 | — | 1545.252 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 528.296 | 615.436 | 844.545 | — | 4679.188 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1064.045 | 1196.022 | 1424.495 | — | 6013.77 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 480.439 | 491.737 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 471.863 | 483.702 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 890.373 | — | — | — | 5064.777 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 787.484 | — | — | — | 5179.057 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 59.003 | — |
| L6-2 | ja-JP | 56.821 | — |
| L6-5 | en-US | — | 233.956 |
| L6-5 | ja-JP | — | 281.397 |
