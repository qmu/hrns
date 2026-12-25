# hrns desktop text v4 · background · live · vm · 2026-12-25T15:29:35.186348+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bf990af555dc7aadc6537ebcafda4c3c7f964a1
Binary SHA-256 `ed69e0dad7a83cce1b1919bc314f693fe181ef0dd9fd47f5a75e3a99eded3e6e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-1 | ja-JP | — | 7471.962 | 8399.165 | 8691.206 | — | 29940.514 | 5 | 0 | 0 | fail | — | False |
| L5-2 | en-US | — | 7591.473 | 7919.743 | 8157.813 | — | 19973.701 | 4 | 0 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 8005.446 | 8615.225 | 8994.364 | — | 23357.466 | 4 | 0 | 0 | pass | True | False |
| L5-3 | en-US | — | 5039.557 | 5584.013 | 5873.507 | 18754.639 | 19044.648 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 7426.26 | 7898.261 | 8051.628 | — | 34923.849 | 8 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 3620.678 | 6277.745 | 7243.143 | 39673.439 | 39695.621 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2184.032 | 4100.44 | 5167.659 | — | 24677.911 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 3098.584 | 3426.774 | 3572.799 | — | 5814.314 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3321.583 | 3648.669 | 3803.022 | — | 6036.68 | 2 | 0 | 0 | pass | True | False |

State success 8/8 measured. Verifier rejected 0/8 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_background
