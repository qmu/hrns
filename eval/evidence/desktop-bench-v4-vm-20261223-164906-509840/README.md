# hrns desktop text v4 · background · offline · vm · 2026-12-23T07:49:41.499694+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 564af4188cb1c7bb6e13a915225f80fcf598f80d
Binary SHA-256 `09123df292f08a8a563d27ebacfa6211ad5b906cdf9255b236a040c93ede9cca`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 888.44 | 1333.987 | 1502.69 | — | 13060.075 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 659.235 | 1104.947 | 1309.992 | — | 13451.032 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 706.162 | 1070.97 | 1206.775 | — | 3109.953 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 524.833 | 902.488 | 1043.549 | — | 3029.48 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 824.265 | 837.719 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 835.538 | 850.496 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1522.508 | 1537.049 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1030.464 | 1041.234 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 520.691 | 808.919 | 952.253 | — | 3837.447 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 507.473 | 792.802 | 932.076 | — | 3702.454 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 523.8 | — | — | — | 536.249 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 531.781 | — | — | — | 546.051 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
