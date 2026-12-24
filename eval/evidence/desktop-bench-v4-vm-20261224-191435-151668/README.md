# hrns desktop text v4 · background · offline · vm · 2026-12-24T10:15:04.477760+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1493.31 | 1507.14 | 1694.439 | — | 11839.654 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1736.187 | 1736.694 | 1914.425 | — | 11611.15 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1278.701 | 1280.886 | 1432.511 | — | 4754.741 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1186.409 | 1189.097 | 1349.869 | — | 4867.917 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 674.527 | 681.259 | 825.342 | — | 4814.749 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 583.122 | 589.417 | 723.843 | — | 4700.261 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 485.415 | 516.275 | 660.141 | — | 7462.521 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 465.479 | 494.776 | 638.933 | — | 6136.108 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 814.385 | 814.946 | 1016.607 | — | 2590.205 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 769.494 | 770.056 | 902.711 | — | 2583.571 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
