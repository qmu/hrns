# hrns desktop text v4 · background · offline · vm · 2026-12-23T06:39:22.897724+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 693.213 | 1156.372 | 1346.391 | — | 14831.834 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 559.579 | 1000.284 | 1163.591 | — | 12917.404 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 755.002 | 1119.343 | 1272.764 | — | 3180.503 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 605.818 | 984.395 | 1136.022 | — | 2898.708 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 910.387 | 924.707 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 835.195 | 850.676 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1463.777 | 1476.044 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1001.982 | 1012.485 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 864.252 | 1154.265 | 1301.617 | — | 4329.894 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 533.364 | 816.789 | 958.065 | — | 3731.088 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 584.678 | — | — | — | 596.646 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 524.87 | — | — | — | 536.389 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
