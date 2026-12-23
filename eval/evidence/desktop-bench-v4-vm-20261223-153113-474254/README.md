# hrns desktop text v4 · background · offline · vm · 2026-12-23T06:31:45.700237+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1265.142 | 1287.855 | 1520.599 | — | 13159.722 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1001.961 | 1012.75 | 1193.637 | — | 11450.885 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1619.522 | 1624.096 | 2040.321 | — | 5797.648 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1265.266 | 1267.778 | 1482.726 | — | 4926.989 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 721.247 | 728.682 | 957.989 | — | 4842.138 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 633.772 | 634.448 | 779.925 | — | 4689.677 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 667.935 | 712.598 | 865.031 | — | 7935.225 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 500.337 | 540.762 | 686.321 | — | 6439.719 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 819.11 | 830.58 | 1015.655 | — | 2622.234 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 816.691 | 826.666 | 970.881 | — | 2643.305 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
