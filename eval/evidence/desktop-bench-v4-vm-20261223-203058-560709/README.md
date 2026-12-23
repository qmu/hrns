# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T11:31:39.298645+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f7e9c08e21b4e6694824173a0b12705750ce78a
Binary SHA-256 `ea54e27d9076b6632f9c58d01f48b65ed864349f0f114054913674ab20840717`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1017.274 | 1150.517 | 1419.935 | — | 4139.928 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 670.601 | 712.64 | 958.359 | — | 3314.929 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 662.087 | 708.295 | 891.504 | — | 1813.19 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 892.783 | 1070.174 | 1223.8 | — | 2105.745 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 558.097 | 630.801 | 863.644 | — | 4808.121 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 996.833 | 1143.964 | 1414.541 | — | 7004.843 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 1400.695 | 1416.201 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 844.827 | 866.494 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1140.385 | — | — | — | 6252.199 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 748.413 | — | — | — | 4945.877 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 70.869 | — |
| L6-2 | ja-JP | 66.73 | — |
| L6-5 | en-US | — | 468.092 |
| L6-5 | ja-JP | — | 254.717 |
