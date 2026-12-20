# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T05:43:21.183969+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6b4f031d5daa5c990ef2a1a31e7a2f683b38ffcd
Binary SHA-256 `4415f2c6138007ce906f76a55206dd3d47a596c9ab665879cdaf9bdb131fc235`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1358.483 | 1367.195 | 2071.757 | — | 9804.124 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1245.313 | 1247.586 | 1418.436 | — | 9947.078 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 475.634 | 491.24 | 632.054 | 10219.92 | 10232.3 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 445.976 | 458.639 | 601.832 | 10267.911 | 10279.297 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9224.129 | 9233.707 | 9461.964 | — | 9948.547 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 7127.978 | 7137.729 | 7364.933 | — | 7836.375 | 8 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 491.169 | 535.508 | 744.076 | — | 1474.537 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 496.305 | 544.557 | 757.87 | — | 1486.272 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 560.957 | 588.974 | 743.858 | — | 5335.688 | 12 | 0 | 12 | pass |
| L7-5 (drive) | ja-JP | — | 516.251 | 537.296 | 711.019 | — | 5153.316 | 12 | 0 | 13 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2071.757 | 2723.094 | 855.326 | 942.83 | 9804.124 | — | — | — |
| L7-1 | ja-JP | 1418.436 | 2128.902 | 834.453 | 1078.958 | 9947.078 | — | — | — |
| L7-2 | en-US | -9397.93 | -8665.773 | 1038.895 | 1126.107 | 10232.3 | 202.316 | — | — |
| L7-2 | ja-JP | -9401.585 | -8866.673 | 935.486 | 1130.504 | 10279.297 | 275.88 | — | — |
| L7-3 | en-US | 9461.964 | 9937.756 | 1082.005 | 1164.843 | 9948.547 | — | 340.086 | — |
| L7-3 | ja-JP | 7364.933 | 7826.161 | 1093.299 | 1156.305 | 7836.375 | — | 1257.5 | — |
| L7-4 | en-US | 744.076 | — | 1212.052 | 1212.052 | 1474.537 | — | — | — |
| L7-4 | ja-JP | 757.87 | — | 1233.031 | 1233.031 | 1486.272 | — | — | — |
| L7-5 | en-US | 743.858 | 1426.506 | 899.494 | 1072.051 | 5335.688 | — | — | 55.021 |
| L7-5 | ja-JP | 711.019 | 1419.903 | 759.959 | 1104.497 | 5153.316 | — | — | 49.427 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
