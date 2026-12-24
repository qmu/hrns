# hrns desktop text v4 · background + guide · offline · vm · 2026-12-24T00:05:23.896838+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 3655.31 | 3777.089 | 4006.526 | — | 6672.099 | 6 | 3 | 2 | pass | True | False |
| L6-1 (background) | ja-JP | — | 561.415 | 599.475 | 836.605 | — | 3115.448 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 644.112 | 664.154 | 852.629 | — | 1788.024 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 841.428 | 886.846 | 1027.546 | — | 2290.473 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 1003.238 | 1236.779 | 1464.578 | — | 5436.985 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 649.353 | 733.608 | 975.304 | — | 4502.512 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 440.243 | 452.242 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 473.807 | 484.028 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 799.284 | — | — | — | 5231.677 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 789.686 | — | — | — | 4996.244 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 136.311 | — |
| L6-2 | ja-JP | 291.238 | — |
| L6-5 | en-US | — | 332.391 |
| L6-5 | ja-JP | — | 313.335 |
