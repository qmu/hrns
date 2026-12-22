# hrns desktop text v4 · background · offline · vm · 2026-12-22T15:57:40.528248+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 82486ef6a56f162f088addf895284d87fc72517b
Binary SHA-256 `c8245a48d269ae6d29cd1011aefe60008b53edc050d50407ad4d4500a34c2a0e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3559.923 | — | — | — | 3683.964 | 3 | 1 | 0 | fail | — | False |
| L5-1 | ja-JP | — | 1655.947 | — | — | — | 1764.797 | 3 | 1 | 0 | fail | False | False |
| L5-2 | en-US | — | 3261.599 | 3282.523 | 3636.07 | — | 11846.623 | 8 | 1 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 5960.674 | 5963.851 | 6384.981 | — | 11744.919 | 8 | 1 | 0 | pass | True | False |
| L5-3 | en-US | — | 1091.406 | 1100.114 | 1239.513 | — | 5581.45 | 8 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 1015.751 | 1023.176 | 1161.942 | — | 5695.975 | 8 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 906.2 | 906.82 | 1102.924 | — | 12010.064 | 16 | 0 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2216.943 | 2249.221 | 2553.214 | — | 15521.476 | 14 | 0 | 0 | pass | True | False |
| L5-5 | en-US | — | 1808.206 | 1835.749 | 2005.584 | — | 4480.277 | 6 | 1 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 4791.981 | 4840.988 | 5411.804 | — | 7781.832 | 6 | 1 | 0 | pass | True | False |

State success 8/9 measured. Verifier rejected 0/8 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- unsupported_background
