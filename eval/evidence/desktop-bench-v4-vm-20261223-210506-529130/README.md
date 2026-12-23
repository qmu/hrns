# hrns desktop text v4 · background + guide · offline · vm · 2026-12-23T12:05:34.413668+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 3920.338 | 4031.72 | 4256.321 | — | 6909.361 | 6 | 3 | 2 | pass | True | False |
| L6-1 (background) | ja-JP | — | 611.169 | 649.93 | 882.053 | — | 3246.495 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 621.994 | 639.295 | 801.504 | — | 1686.261 | 3 | 0 | 0 | pass | True | False |
| L6-2 (background) | ja-JP | — | 726.734 | 745.724 | 946.633 | — | 2314.527 | 3 | 0 | 0 | pass | True | False |
| L6-3 (background) | en-US | — | 1285.208 | 1452.151 | 1676.146 | — | 5622.317 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 504.378 | 543.913 | 779.453 | — | 4298.534 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 480.138 | 492.227 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 492.847 | 503.13 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 750.446 | — | — | — | 5016.061 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 730.436 | — | — | — | 4971.245 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | 95.156 | — |
| L6-2 | ja-JP | 320.666 | — |
| L6-5 | en-US | — | 290.076 |
| L6-5 | ja-JP | — | 284.868 |
