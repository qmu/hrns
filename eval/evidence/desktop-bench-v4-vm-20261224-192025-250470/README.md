# hrns desktop text v4 · background + guide · offline · vm · 2026-12-24T10:20:54.403705+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1259.147 | 1389.476 | 1688.171 | — | 4173.251 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 651.734 | 723.806 | 1228.43 | — | 3686.49 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 606.733 | 623.36 | 790.988 | — | 1713.753 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 557.522 | 576.064 | 719.324 | — | 1619.458 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 614.237 | 710.892 | 941.45 | — | 5618.477 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 905.251 | 984.868 | 1219.141 | — | 4834.525 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 513.32 | 525.697 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 514.061 | 524.924 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 926.238 | — | — | — | 5261.413 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 718.475 | — | — | — | 5093.904 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 75.357 | — |
| L6-2 | ja-JP | 84.95 | — |
| L6-5 | en-US | — | 260.612 |
| L6-5 | ja-JP | — | 324.884 |
