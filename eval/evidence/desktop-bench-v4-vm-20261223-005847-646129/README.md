# hrns desktop text v4 · background + drive · offline · vm · 2026-12-22T15:59:38.205823+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 87ab89da8f7e3d2ae3a5319809204947dc45874d
Binary SHA-256 `c8245a48d269ae6d29cd1011aefe60008b53edc050d50407ad4d4500a34c2a0e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 2562.284 | — | — | — | 2720.626 | 4 | 1 | 0 | fail (confirmation_required) | False | False |
| L7-1 (background) | ja-JP | — | 1311.356 | — | — | — | 1371.192 | 4 | 1 | 0 | fail (confirmation_required) | False | False |
| L7-2 (background) | en-US | — | 644.118 | 675.273 | 825.467 | 10658.176 | 10728.518 | 9 | 1 | 0 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 1132.015 | 1151.806 | 1578.92 | 11298.705 | 11327.856 | 9 | 1 | 0 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9470.561 | 9515.26 | 9868.096 | — | 10557.954 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6292.199 | 6308.83 | 6606.116 | — | 7246.121 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 1555.767 | 1635.344 | 2014.559 | — | 6052.839 | 7 | 0 | 9 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 1078.013 | 1215.019 | 1629.903 | — | 5569.913 | 7 | 0 | 9 | pass | True | False |
| L7-5 (drive) | en-US | — | 975.095 | 1077.726 | 1331.888 | — | 16940.904 | 11 | 0 | 16 | fail (overlay_draw_timeout) | False | False |
| L7-5 (drive) | ja-JP | — | 9302.461 | 10005.777 | — | — | 10835.958 | 1 | 0 | 1 | fail (overlay_ready_timeout) | False | False |

State success 6/10 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 221.696 | 507.835 | 2720.626 | — | — | — |
| L7-1 | ja-JP | — | — | 165.556 | 282.618 | 1371.192 | — | — | — |
| L7-2 | en-US | -9206.793 | -6803.456 | 2757.499 | 4130.19 | 10728.518 | 696.258 | — | — |
| L7-2 | ja-JP | -8461.536 | -6812.251 | 2538.703 | 4081.614 | 11327.856 | 1287.4 | — | — |
| L7-3 | en-US | 9868.096 | 10520.542 | 1193.818 | 8779.696 | 10557.954 | — | 746.834 | — |
| L7-3 | ja-JP | 6606.116 | 7211.938 | 1040.793 | 5545.251 | 7246.121 | — | 496.537 | — |
| L7-4 | en-US | 2014.559 | 3176.361 | 1626.918 | 2556.947 | 6052.839 | — | — | — |
| L7-4 | ja-JP | 1629.903 | 2675.13 | 1543.809 | 2153.953 | 5569.913 | — | — | — |
| L7-5 | en-US | 1331.888 | 2345.68 | 1866.034 | 4122.158 | 16940.904 | — | — | — |
| L7-5 | ja-JP | — | — | 2953.653 | 2953.653 | 10835.958 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- overlay_draw_timeout

- overlay_ready_timeout

- state or operation mismatch
