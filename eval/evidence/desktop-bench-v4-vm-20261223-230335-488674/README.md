# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T14:04:05.506910+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1344.041 | 1344.701 | 1507.495 | — | 9464.915 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1925.283 | 1927.53 | 2106.124 | — | 9972.023 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 566.942 | 603.993 | 760.28 | 10337.926 | 10352.19 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 477.092 | 511.39 | 649.003 | 10311.297 | 10323.608 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9147.479 | 9161.254 | 9428.601 | — | 9928.34 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6408.96 | 6422.283 | 6683.219 | — | 7435.676 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 686.5 | 781.651 | 1002.864 | — | 4256.159 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 492.646 | 547.485 | 797.623 | — | 4112.04 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 584.561 | 619.903 | 773.091 | — | 5337.861 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 519.195 | 544.8 | 738.872 | — | 5666.749 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1507.495 | 2041.928 | 886.528 | 927.117 | 9464.915 | — | — | — |
| L7-1 | ja-JP | 2106.124 | 2651.708 | 814.96 | 986.265 | 9972.023 | — | — | — |
| L7-2 | en-US | -9282.174 | -6902.867 | 2825.905 | 4103.693 | 10352.19 | 309.736 | — | — |
| L7-2 | ja-JP | -9359.357 | -6824.828 | 2921.435 | 3945.273 | 10323.608 | 315.248 | — | — |
| L7-3 | en-US | 9428.601 | 9909.245 | 827.251 | 8760.601 | 9928.34 | — | 312.965 | — |
| L7-3 | ja-JP | 6683.219 | 7412.351 | 1084.855 | 6007.382 | 7435.676 | — | 566.736 | — |
| L7-4 | en-US | 1002.864 | 1933.79 | 1161.235 | 1597.435 | 4256.159 | — | — | — |
| L7-4 | ja-JP | 797.623 | 1732.7 | 1275.792 | 1479.396 | 4112.04 | — | — | — |
| L7-5 | en-US | 773.091 | 1453.296 | 794.794 | 1082.506 | 5337.861 | — | — | 63.603 |
| L7-5 | ja-JP | 738.872 | 1243.344 | 931.311 | 1009.382 | 5666.749 | — | — | 124.504 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
