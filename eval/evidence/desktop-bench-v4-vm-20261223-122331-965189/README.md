# hrns desktop text v4 · background · offline · vm · 2026-12-23T03:24:09.667036+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1839.594 | 1861.397 | 2156.117 | — | 12895.569 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1570.24 | 1577.694 | 1747.246 | — | 11736.735 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1441.551 | 1442.137 | 1629.722 | — | 4952.125 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1223.637 | 1224.217 | 1383.35 | — | 4613.362 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 664.304 | 664.871 | 807.238 | — | 4801.918 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 790.136 | 799.871 | 938.131 | — | 5087.581 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 543.316 | 577.11 | 741.097 | — | 7571.299 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 534.909 | 574.057 | 719.775 | — | 6322.717 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 945.838 | 946.362 | 1086.483 | — | 2700.564 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 858.755 | 868.339 | 1010.139 | — | 2605.393 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
