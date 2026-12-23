# hrns desktop text v4 · background · offline · vm · 2026-12-23T12:06:49.635992+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 681.68 | 1124.634 | 1281.601 | — | 12611.027 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 792.107 | 1238.311 | 1387.481 | — | 12462.783 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 811.056 | 1178.326 | 1419.016 | — | 3246.572 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 470.597 | 848.243 | 987.097 | — | 2731.955 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 789.679 | 800.699 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 743.437 | 755.594 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1442.205 | 1459.256 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 998.263 | 1010.244 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 532.699 | 824.29 | 966.836 | — | 3808.937 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 488.459 | 769.61 | 911.284 | — | 3625.542 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 474.902 | — | — | — | 485.344 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 495.111 | — | — | — | 507.248 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
