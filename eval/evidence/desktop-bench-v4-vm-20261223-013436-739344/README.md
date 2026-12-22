# hrns desktop text v4 · background · offline · vm · 2026-12-22T16:35:13.984545+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9f075eda685acb6a3706ddca5d8955e738f6a22e
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1041.541 | 1055.285 | 1278.77 | — | 3273.757 | 5 | 1 | 1 | fail | False | False |
| L5-1 | ja-JP | — | 1044.3 | 1055.497 | 1313.557 | — | 3523.628 | 5 | 1 | 1 | fail | False | False |
| L5-2 | en-US | — | 3029.611 | 3035.033 | 3227.158 | — | 7771.607 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 2251.766 | 2254.578 | 2503.158 | — | 6487.202 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 879.419 | 880.034 | 1030.379 | — | 4929.337 | 7 | 0 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 828.873 | 835.576 | 971.486 | — | 4972.418 | 7 | 0 | 1 | pass | True | False |
| L5-4 | en-US | — | 614.125 | 625.904 | 783.338 | — | 7800.566 | 9 | 0 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 658.918 | 670.375 | 815.175 | — | 6590.842 | 8 | 0 | 7 | pass | True | False |
| L5-5 | en-US | — | 963.498 | 969.57 | 1109.509 | — | 2770.175 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 863.909 | 872.782 | 1016.739 | — | 2578.845 | 5 | 1 | 1 | pass | True | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required
