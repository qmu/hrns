# hrns desktop text v4 · background + drive · offline · vm · 2026-12-25T07:25:50.365614+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5f9584e769e1bcb25531ad840b5dd7502de84afd
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1920.395 | 1932.078 | 2237.92 | — | 12621.119 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 2140.93 | 2148.009 | 2491.299 | — | 13961.458 | 15 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 605.246 | 647.665 | 814.857 | 10509.034 | 10522.723 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 670.071 | 727.633 | 900.134 | 10411.508 | 10425.398 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9258.392 | 9276.62 | 9670.808 | — | 10290.232 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6617.147 | 6643.625 | 6978.132 | — | 7647.831 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 767.661 | 1004.402 | 1377.5 | — | 6025.203 | 8 | 0 | 8 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 1468.377 | 1680.844 | 1963.295 | — | 6274.891 | 8 | 0 | 8 | pass | True | False |
| L7-5 (drive) | en-US | — | 1374.545 | 1924.914 | 2209.048 | — | 8658.512 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 3954.053 | 4058.233 | 4414.314 | — | 11951.7 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2237.92 | 2851.741 | 1084.993 | 1286.916 | 12621.119 | — | — | — |
| L7-1 | ja-JP | 2491.299 | 3113.033 | 1070.913 | 1333.343 | 13961.458 | — | — | — |
| L7-2 | en-US | -9213.581 | -6830.479 | 2875.94 | 3932.257 | 10522.723 | 494.285 | — | — |
| L7-2 | ja-JP | -9128.253 | -6849.53 | 2823.574 | 4000.229 | 10425.398 | 397.011 | — | — |
| L7-3 | en-US | 9670.808 | 10274.535 | 1102.652 | 8806.783 | 10290.232 | — | 552.9 | — |
| L7-3 | ja-JP | 6978.132 | 7632.631 | 1141.621 | 1321.132 | 7647.831 | — | 864.65 | — |
| L7-4 | en-US | 1377.5 | 2527.913 | 1864.344 | 2191.558 | 6025.203 | — | — | — |
| L7-4 | ja-JP | 1963.295 | 2960.574 | 1822.781 | 2073.729 | 6274.891 | — | — | — |
| L7-5 | en-US | 2209.048 | 3016.908 | 1118.67 | 2544.033 | 8658.512 | — | — | 74.805 |
| L7-5 | ja-JP | 4414.314 | 5361.125 | 1291.65 | 2738.514 | 11951.7 | — | — | 102.805 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
