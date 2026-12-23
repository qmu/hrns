# hrns desktop text v4 · background · live · vm · 2026-12-23T06:56:46.656249+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2007.122 | — | — | — | 10499.362 | 1 | 1 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 2408.905 | 5489.581 | 5882.392 | — | 41763.775 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 9878.442 | 10191.08 | 10328.096 | — | 39632.965 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 5017.617 | 5323.789 | 5469.882 | — | 10696.535 | 3 | 1 | 3 | fail | False | False |
| L4-3 | en-US | — | 2474.608 | 4314.617 | 4598.711 | — | 41757.534 | 3 | 1 | 1 | fail | True | False |
| L4-3 | ja-JP | — | 2444.602 | 4313.72 | 4588.335 | — | 32392.498 | 4 | 1 | 2 | pass | True | False |
| L4-4 | en-US | — | 3505.486 | 7691.974 | 7928.827 | — | 50038.753 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 3193.633 | 5378.468 | 5625.552 | — | 8596.783 | 2 | 1 | 0 | fail | False | False |
| L4-5 | en-US | — | — | — | — | 1825.364 | 1845.115 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1874.47 | 1889.307 | 0 | 1 | 0 | pass | True | False |

State success 7/10 measured. Verifier rejected 0/7 state successes.

- confirmation_required

- decision_failed

- unsupported_background
