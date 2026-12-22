# hrns desktop text v4 · background · offline · vm · 2026-12-22T15:57:26.359007+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 82486ef6a56f162f088addf895284d87fc72517b
Binary SHA-256 `c8245a48d269ae6d29cd1011aefe60008b53edc050d50407ad4d4500a34c2a0e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2968.983 | 3578.448 | — | — | 4228.207 | 1 | 0 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 1255.89 | 1306.009 | 2069.607 | — | 6493.328 | 6 | 0 | 6 | pass | True | False |
| L4-2 | en-US | — | 2283.704 | 2330.624 | 2621.896 | — | 10124.2 | 6 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1056.98 | 1091.184 | 1557.776 | — | 6385.544 | 5 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 2080.571 | 2081.401 | 3263.311 | — | 4168.288 | 3 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | — | — | — | — | 2150.55 | 1 | 0 | 0 | fail | False | False |
| L4-4 | en-US | — | 2351.043 | 2783.001 | 4051.948 | — | 10794.301 | 7 | 0 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 1556.675 | 1582.845 | 1820.835 | — | 5852.388 | 7 | 0 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 1110.016 | 1143.58 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 857.037 | 886.841 | 0 | 1 | 0 | pass | True | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
