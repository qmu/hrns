# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T15:22:04.688783+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1208.955 | 1329.532 | 1588.664 | — | 4179.318 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 595.612 | 634.179 | 864.024 | — | 3158.906 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 627.275 | 717.335 | 882.049 | — | 1755.697 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 614.486 | 637.504 | 786.351 | — | 1663.965 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 613.396 | 680.159 | 916.018 | — | 5612.747 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1154.602 | 1214.877 | 1439.977 | — | 5039.443 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 436.679 | 447.538 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 622.828 | 632.916 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 729.932 | — | — | — | 4979.428 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 628.476 | — | — | — | 4975.361 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 59.977 | — |
| L6-2 | ja-JP | 78.343 | — |
| L6-5 | en-US | — | 315.659 |
| L6-5 | ja-JP | — | 282.211 |
