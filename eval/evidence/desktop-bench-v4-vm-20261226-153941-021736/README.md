# hrns desktop text v4 · background + drive · offline · vm · 2026-12-26T06:40:13.564648+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `9b366e7c051639b8198830dfe3c26039f6fa3cb573069d368decadc6c90e7687`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1213.606 | 1221.316 | 1405.862 | — | 9204.436 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1715.974 | 1716.472 | 1879.796 | — | 9496.499 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 463.637 | 503.039 | 639.907 | 10317.033 | 10327.867 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 532.009 | 563.519 | 709.099 | 10534.555 | 10569.387 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9523.291 | 9535.874 | 9844.614 | — | 10505.582 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6724.038 | 6734.144 | 6964.884 | — | 7536.979 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 906.235 | 1089.152 | 1336.852 | — | 5335.868 | 8 | 0 | 8 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 1080.492 | 1240.73 | 1475.652 | — | 5585.869 | 8 | 0 | 8 | pass | True | False |
| L7-5 (drive) | en-US | — | 923.013 | 961.766 | 1153.116 | — | 7233.464 | 6 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 1127.847 | 1181.788 | 1354.05 | — | 7311.096 | 6 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1405.862 | 1990.683 | 845.026 | 936.492 | 9204.436 | — | — | — |
| L7-1 | ja-JP | 1879.796 | 2405.912 | 842.213 | 939.805 | 9496.499 | — | — | — |
| L7-2 | en-US | -9368.402 | -6895.354 | 2868.239 | 3997.042 | 10327.867 | 319.558 | — | — |
| L7-2 | ja-JP | -9312.277 | -6897.182 | 2828.238 | 4140.149 | 10569.387 | 548.011 | — | — |
| L7-3 | en-US | 9844.614 | 10464.331 | 1120.99 | 8782.378 | 10505.582 | — | 731.424 | — |
| L7-3 | ja-JP | 6964.884 | 7502.991 | 1153.924 | 1253.14 | 7536.979 | — | 861.933 | — |
| L7-4 | en-US | 1336.852 | 2171.652 | 1587.166 | 1727.867 | 5335.868 | — | — | — |
| L7-4 | ja-JP | 1475.652 | 2308.929 | 1653.87 | 1765.727 | 5585.869 | — | — | — |
| L7-5 | en-US | 1153.116 | 1750.442 | 1069.438 | 1229.143 | 7233.464 | — | — | 92.591 |
| L7-5 | ja-JP | 1354.05 | 1993.49 | 1089.23 | 1329.468 | 7311.096 | — | — | 74.291 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
