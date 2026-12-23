# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T15:18:23.773059+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1255.654 | 1263.834 | 1441.166 | — | 9458.571 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1425.794 | 1428.279 | 1616.701 | — | 10221.178 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 516.335 | 584.4 | 768.779 | 10361.467 | 10374.142 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 526.099 | 574.537 | 727.004 | 10401.139 | 10413.724 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9235.866 | 9249.797 | 9511.541 | — | 9945.698 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6333.443 | 6345.847 | 6615.129 | — | 7265.422 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 534.087 | 602.202 | 827.445 | — | 3870.248 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 491.82 | 530.508 | 759.187 | — | 3899.633 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 572.078 | 607.415 | 828.176 | — | 5989.406 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 550.799 | 593.93 | 768.435 | — | 6124.288 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1441.166 | 2015.026 | 899.281 | 977.64 | 9458.571 | — | — | — |
| L7-1 | ja-JP | 1616.701 | 2154.171 | 886.988 | 1005.54 | 10221.178 | — | — | — |
| L7-2 | en-US | -9243.449 | -6868.88 | 2868.362 | 3966.067 | 10374.142 | 361.914 | — | — |
| L7-2 | ja-JP | -9325.749 | -6867.088 | 2876.787 | 3919.021 | 10413.724 | 360.971 | — | — |
| L7-3 | en-US | 9511.541 | 9930.599 | 766.117 | 8831.549 | 9945.698 | — | 401.612 | — |
| L7-3 | ja-JP | 6615.129 | 7234.713 | 968.894 | 5981.769 | 7265.422 | — | 488.973 | — |
| L7-4 | en-US | 827.445 | 1587.941 | 1150.415 | 1319.606 | 3870.248 | — | — | — |
| L7-4 | ja-JP | 759.187 | 1664.554 | 1306.418 | 1410.377 | 3899.633 | — | — | — |
| L7-5 | en-US | 828.176 | 1512.027 | 1008.857 | 1165.258 | 5989.406 | — | — | 70.374 |
| L7-5 | ja-JP | 768.435 | 1515.826 | 1005.084 | 1189.329 | 6124.288 | — | — | 66.549 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
