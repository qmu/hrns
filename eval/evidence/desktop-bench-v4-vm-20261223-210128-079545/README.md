# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T12:01:59.958369+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1601.082 | 1610.462 | 1795.451 | — | 10382.726 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1688.283 | 1690.425 | 1866.435 | — | 9407.388 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 550.756 | 595.038 | 736.561 | 10372.741 | 10387.204 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 557.292 | 592.323 | 727.41 | 10485.475 | 10500.065 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9182.884 | 9196.49 | 9529.272 | — | 9974.653 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6329.039 | 6346.924 | 6631.555 | — | 7393.015 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 533.199 | 587.325 | 843.391 | — | 3838.673 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 570.647 | 637.526 | 841.274 | — | 3693.107 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 643.98 | 683.648 | 872.565 | — | 5782.242 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 548.225 | 662.695 | 830.299 | — | 5919.896 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1795.451 | 2400.749 | 907.179 | 1138.619 | 10382.726 | — | — | — |
| L7-1 | ja-JP | 1866.435 | 2431.619 | 818.956 | 920.038 | 9407.388 | — | — | — |
| L7-2 | en-US | -9280.755 | -6914.409 | 2825.794 | 4020.828 | 10387.204 | 369.888 | — | — |
| L7-2 | ja-JP | -9304.179 | -6876.396 | 2876.843 | 4001.966 | 10500.065 | 468.476 | — | — |
| L7-3 | en-US | 9529.272 | 9960.897 | 848.206 | 8822.699 | 9974.653 | — | 418.769 | — |
| L7-3 | ja-JP | 6631.555 | 7377.877 | 1143.495 | 5967.291 | 7393.015 | — | 517.318 | — |
| L7-4 | en-US | 843.391 | 1585.668 | 1142.231 | 1304.124 | 3838.673 | — | — | — |
| L7-4 | ja-JP | 841.274 | 1599.023 | 1139.948 | 1322.301 | 3693.107 | — | — | — |
| L7-5 | en-US | 872.565 | 1444.306 | 878.525 | 1033.184 | 5782.242 | — | — | 113.369 |
| L7-5 | ja-JP | 830.299 | 1442.845 | 973.45 | 1125.215 | 5919.896 | — | — | 63.566 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
