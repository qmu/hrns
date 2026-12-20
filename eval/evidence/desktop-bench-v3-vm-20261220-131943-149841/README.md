# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T04:22:26.732354+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 25e1021a97f5e014821fa7a65e0b94e508449a66
Binary SHA-256 `05c22018750cbda2702426607d56648832f5428b3acdca4528456b8a592b6bb6`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1277.521 | 1284.597 | 1985.951 | — | 9516.116 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1711.921 | 1713.994 | 1869.454 | — | 9900.796 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 474.708 | 489.431 | 628.773 | 10203.73 | 10214.224 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 464.395 | 478.615 | 621.781 | 10210.898 | 10221.399 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9251.884 | 9262.283 | 9485.113 | — | 9998.904 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6128.757 | 6137.617 | 6358.187 | — | 6830.131 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 459.253 | 513.864 | 735.309 | — | 1436.26 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 535.429 | 582.458 | 787.063 | — | 1485.46 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 551.365 | 578.143 | 730.917 | — | 5294.637 | 12 | 0 | 13 | pass |
| L7-5 (drive) | ja-JP | — | 527.411 | 548.029 | 725.078 | — | 5519.116 | 12 | 0 | 12 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1985.951 | 2575.778 | 858.393 | 890.279 | 9516.116 | — | — | — |
| L7-1 | ja-JP | 1869.454 | 2479.68 | 816.539 | 1033.123 | 9900.796 | — | — | — |
| L7-2 | en-US | -9418.159 | -8724.61 | 1044.479 | 1139.161 | 10214.224 | 167.292 | — | — |
| L7-2 | ja-JP | -9414.161 | -8883.286 | 900.989 | 1124.221 | 10221.399 | 185.457 | — | — |
| L7-3 | en-US | 9485.113 | 9986.732 | 1085.571 | 1158.268 | 9998.904 | — | 366.983 | — |
| L7-3 | ja-JP | 6358.187 | 6819.609 | 1098.988 | 1147.96 | 6830.131 | — | 241.879 | — |
| L7-4 | en-US | 735.309 | — | 1171.548 | 1171.548 | 1436.26 | — | — | — |
| L7-4 | ja-JP | 787.063 | — | 1169.909 | 1169.909 | 1485.46 | — | — | — |
| L7-5 | en-US | 730.917 | 1269.304 | 921.198 | 950.947 | 5294.637 | — | — | 65.048 |
| L7-5 | ja-JP | 725.078 | 1406.904 | 932.232 | 1081.33 | 5519.116 | — | — | 50.061 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
