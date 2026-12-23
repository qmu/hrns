# hrns desktop text v4 · background · offline · vm · 2026-12-23T11:59:48.033672+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1482.394 | 1498.337 | 1680.208 | — | 12788.553 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1746.064 | 1755.582 | 1981.491 | — | 12185.366 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1603.118 | 1605.746 | 1931.518 | — | 5479.973 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1314.701 | 1320.678 | 1565.878 | — | 5072.242 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 742.738 | 753.58 | 909.202 | — | 4796.157 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 708.423 | 715.801 | 848.44 | — | 4956.928 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 588.991 | 616.608 | 765.289 | — | 7662.732 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 510.781 | 540.524 | 691.988 | — | 6251.907 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 887.055 | 903.934 | 1040.743 | — | 2663.117 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 870.093 | 884.257 | 1046.39 | — | 2803.687 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
