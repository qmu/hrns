# hrns desktop text v4 · background · live · vm · 2026-12-26T07:05:13.542147+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `9b366e7c051639b8198830dfe3c26039f6fa3cb573069d368decadc6c90e7687`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3552.333 | 3964.233 | 4137.125 | 20142.32 | 20196.14 | 5 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 2620.133 | 3043.257 | 3212.868 | 16605.004 | 16631.312 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 2821.696 | 3105.431 | 3259.215 | 10324.979 | 10372.719 | 4 | 0 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 2753.877 | 3039.64 | 3178.934 | 10491.54 | 10547.554 | 4 | 0 | 0 | pass | True | False |
| L5-3 | en-US | — | 3155.553 | 3603.479 | 3732.298 | 11373.334 | 11398.835 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 2994.179 | 3442.426 | 3572.752 | 18740.193 | 18771.276 | 6 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 1950.583 | 4173.113 | 4405.93 | 24934.87 | 24951.66 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2018.605 | 3814.349 | 4046.793 | 26433.622 | 26451.953 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 2766.538 | 3094.216 | 3224.695 | — | 5100.011 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 2695.371 | 3024.082 | 3180.761 | — | 6733.536 | 3 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
