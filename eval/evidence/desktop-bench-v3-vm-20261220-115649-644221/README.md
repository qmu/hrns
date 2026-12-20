# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T02:59:31.340136+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 47ec318f8d8060cf1f91943be804b672cc995743
Binary SHA-256 `4347a33a6b64c2f7ae5ea6a2b655ea9e205dbd6cf947a755040a69f884ec5e8d`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1473.822 | 1481.881 | 2211.084 | — | 9775.943 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1132.316 | 1132.823 | 1279.431 | — | 9967.079 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 458.489 | 472.264 | 615.168 | 10186.263 | 10199.863 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 461.444 | 476.468 | 616.104 | 10325.303 | 10336.444 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9339.822 | 9350.248 | 9577.876 | — | 10351.664 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6130.958 | 6143.063 | 6362.643 | — | 6810.066 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 509.089 | 556.858 | 769.574 | — | 1624.235 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 565.379 | 612.456 | 832.629 | — | 1530.913 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 570.048 | 601.536 | 783.258 | — | 5513.693 | 12 | 0 | 12 | pass |
| L7-5 (drive) | ja-JP | — | 554.673 | 576.71 | 763.181 | — | 4723.166 | 12 | 0 | 13 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2211.084 | 2766.852 | 826.201 | 928.345 | 9775.943 | — | — | — |
| L7-1 | ja-JP | 1279.431 | 1847.595 | 861.673 | 1084.788 | 9967.079 | — | — | — |
| L7-2 | en-US | -9390.531 | -8667.608 | 925.887 | 1122.141 | 10199.863 | 194.164 | — | — |
| L7-2 | ja-JP | -9411.172 | -8868.28 | 906.877 | 1119.005 | 10336.444 | 309.168 | — | — |
| L7-3 | en-US | 9577.876 | 10341.578 | 1093.602 | 1158.574 | 10351.664 | — | 471.084 | — |
| L7-3 | ja-JP | 6362.643 | 6800.168 | 1125.786 | 1158.333 | 6810.066 | — | 257.428 | — |
| L7-4 | en-US | 769.574 | — | 1341.28 | 1341.28 | 1624.235 | — | — | — |
| L7-4 | ja-JP | 832.629 | — | 1178.949 | 1178.949 | 1530.913 | — | — | — |
| L7-5 | en-US | 783.258 | 1479.987 | 909.909 | 1127.536 | 5513.693 | — | — | 58.078 |
| L7-5 | ja-JP | 763.181 | 1305.01 | 756.503 | 953.799 | 4723.166 | — | — | 63.808 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
