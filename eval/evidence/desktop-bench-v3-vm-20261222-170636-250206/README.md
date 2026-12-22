# hrns desktop text v3 · background + drive · live · vm · 2026-12-22T08:07:20.011476+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision f290a7b2b4f730e18861089a0c15546a92f85932
Binary SHA-256 `ec772aec170200ef9e12cf78e01122318ef5cbaa3a7a81351eee21573f4c00f9`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 8951.023 | 10563.334 | 10798.884 | — | 58585.172 | 22 | 22 | 0 | pass |
| L7-1 (background) | ja-JP | — | 7215.488 | 9125.497 | 9302.155 | — | 54933.794 | 22 | 22 | 0 | pass |
| L7-2 (background) | en-US | — | 865.925 | 2881.146 | 3043.709 | — | 52411.682 | 24 | 20 | 0 | fail (step_limit) |
| L7-2 (background) | ja-JP | — | 1877.732 | 3975.978 | 4129.96 | — | 49435.119 | 16 | 13 | 0 | fail (unsupported_in_background) |
| L7-3 (background) | en-US | — | 675.363 | 1331.393 | 9207.784 | — | 9656.38 | 1 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 617.209 | 1292.292 | 6314.02 | — | 6830.36 | 1 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 5444.84 | — | — | — | 8945.169 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-4 (drive) | ja-JP | — | 5123.64 | — | — | — | 8298.569 | 1 | 2 | 2 | fail (confirmation_required) |
| L7-5 (drive) | en-US | — | 3944.808 | 8610.701 | 8812.598 | — | 12849.377 | 3 | 4 | 6 | fail (confirmation_required) |
| L7-5 (drive) | ja-JP | — | 4751.399 | — | — | — | 6086.628 | 1 | 2 | 2 | fail (confirmation_required) |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 10798.884 | 11761.907 | 4725.399 | 5150.118 | 58585.172 | — | — | — |
| L7-1 | ja-JP | 9302.155 | 10224.952 | 4229.852 | 5039.867 | 54933.794 | — | — | — |
| L7-2 | en-US | -7009.757 | -2718.126 | 2346.894 | 2526.118 | 52411.682 | 42358.216 | — | — |
| L7-2 | ja-JP | -5910.681 | -2733.256 | 3646.067 | 5104.963 | 49435.119 | 39394.478 | — | — |
| L7-3 | en-US | 9207.784 | 9629.554 | 9275.544 | 9275.544 | 9656.38 | — | 93.62 | — |
| L7-3 | ja-JP | 6314.02 | 6796.201 | 6479.843 | 6479.843 | 6830.36 | — | 192.661 | — |
| L7-4 | en-US | — | — | 8443.448 | 8443.448 | 8945.169 | — | — | — |
| L7-4 | ja-JP | — | — | 7870.085 | 7870.085 | 8298.569 | — | — | — |
| L7-5 | en-US | 8812.598 | — | 2816.499 | 9441.803 | 12849.377 | — | — | — |
| L7-5 | ja-JP | — | — | 5343.765 | 5343.765 | 6086.628 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- step_limit

- unsupported_in_background
