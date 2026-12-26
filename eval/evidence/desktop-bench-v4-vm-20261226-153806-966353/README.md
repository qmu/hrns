# hrns desktop text v4 · background + guide · offline · vm · 2026-12-26T06:38:44.561684+00:00

L6 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `9b366e7c051639b8198830dfe3c26039f6fa3cb573069d368decadc6c90e7687`

One cold trial per language and scenario, including skips and failures. L6-4 starts at text process launch. Other clocks start at the first TUI submission. Interrupt latency starts at the second text submission. Speech is unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L6 replies. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L6-1 (background) | en-US | — | 1659.965 | 1802.286 | 2055.678 | — | 5163.25 | 6 | 3 | 4 | pass | True | False |
| L6-1 (background) | ja-JP | — | 930.625 | 1007.466 | 1245.925 | — | 4248.786 | 6 | 3 | 4 | pass | True | False |
| L6-2 (background) | en-US | — | 991.64 | 1026.515 | 1202.233 | — | 2241.648 | 2 | 0 | 0 | fail (native state or operation mismatch) | True | False |
| L6-2 (background) | ja-JP | — | 969.81 | 994.815 | 1148.848 | — | 2426.565 | 2 | 0 | 0 | fail (native state or operation mismatch) | True | False |
| L6-3 (background) | en-US | — | 1019.641 | 1114.901 | 1356.492 | — | 7293.055 | 7 | 3 | 0 | pass | True | False |
| L6-3 (background) | ja-JP | — | 1776.545 | 1846.641 | 2121.978 | — | 6816.263 | 7 | 3 | 0 | pass | True | False |
| L6-4 (background) | en-US | — | — | — | — | 717.75 | 746.446 | 0 | 1 | 0 | pass | True | False |
| L6-4 (background) | ja-JP | — | — | — | — | 591.08 | 610.559 | 0 | 1 | 0 | pass | True | False |
| L6-5 (guide) | en-US | — | 1001.271 | — | — | — | 5542.725 | 3 | 0 | 2 | pass | True | False |
| L6-5 (guide) | ja-JP | — | 1000.173 | — | — | — | 5643.497 | 3 | 0 | 2 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

| Text interrupt | Locale | Stop (ms) | Bitrate highlight (ms) |
|---|---|---:|---:|
| L6-2 | en-US | — | — |
| L6-2 | ja-JP | — | — |
| L6-5 | en-US | — | 368.991 |
| L6-5 | ja-JP | — | 358.28 |

- native state or operation mismatch
