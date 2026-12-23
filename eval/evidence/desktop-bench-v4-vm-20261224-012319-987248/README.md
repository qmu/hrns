# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T16:23:51.232960+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1384.727 | 1391.852 | 1590.929 | — | 9639.713 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1978.931 | 1981.064 | 2159.037 | — | 10648.911 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 593.086 | 644.873 | 813.758 | 10325.007 | 10340.77 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 516.46 | 556.92 | 710.803 | 10394.496 | 10406.276 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9408.835 | 9420.945 | 9691.782 | — | 10327.461 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6225.329 | 6237.676 | 6515.322 | — | 6997.158 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 548.22 | 622.148 | 866.223 | — | 3913.124 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 549.005 | 611.671 | 837.79 | — | 3881.784 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 685.246 | 729.092 | 979.348 | — | 5447.787 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 521.247 | 549.915 | 702.08 | — | 5745.822 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1590.929 | 2156.163 | 912.372 | 972.055 | 9639.713 | — | — | — |
| L7-1 | ja-JP | 2159.037 | 2696.312 | 880.675 | 1007.382 | 10648.911 | — | — | — |
| L7-2 | en-US | -9189.277 | -6783.269 | 2893.299 | 3847.114 | 10340.77 | 337.735 | — | — |
| L7-2 | ja-JP | -9321.111 | -6928.238 | 2819.238 | 3968.458 | 10406.276 | 374.362 | — | — |
| L7-3 | en-US | 9691.782 | 10314.283 | 971.202 | 9026.0 | 10327.461 | — | 571.231 | — |
| L7-3 | ja-JP | 6515.322 | 6975.589 | 819.464 | 5847.054 | 6997.158 | — | 410.403 | — |
| L7-4 | en-US | 866.223 | 1621.743 | 1167.491 | 1326.633 | 3913.124 | — | — | — |
| L7-4 | ja-JP | 837.79 | 1740.263 | 1164.491 | 1440.642 | 3881.784 | — | — | — |
| L7-5 | en-US | 979.348 | 1508.019 | 792.539 | 1081.42 | 5447.787 | — | — | 60.128 |
| L7-5 | ja-JP | 702.08 | 1370.591 | 946.458 | 1085.968 | 5745.822 | — | — | 76.779 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
