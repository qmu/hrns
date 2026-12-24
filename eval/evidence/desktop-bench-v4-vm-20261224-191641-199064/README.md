# hrns desktop text v4 · background + drive · offline · vm · 2026-12-24T10:17:10.936843+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1409.083 | 1417.266 | 1615.503 | — | 9428.898 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1957.206 | 1959.769 | 2140.244 | — | 10376.59 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 589.019 | 634.826 | 794.287 | 10418.923 | 10430.844 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 512.366 | 554.305 | 694.796 | 10364.237 | 10375.931 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9244.353 | 9256.734 | 9550.649 | — | 10049.404 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6152.333 | 6164.714 | 6388.613 | — | 6883.207 | 7 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 669.366 | 819.708 | 1038.607 | — | 4332.59 | 8 | 0 | 8 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 561.481 | 677.793 | 877.733 | — | 4294.586 | 8 | 0 | 8 | pass | True | False |
| L7-5 (drive) | en-US | — | 682.816 | 719.18 | 885.379 | — | 6259.089 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 825.714 | 859.672 | 1076.2 | — | 6818.934 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1615.503 | 2165.408 | 867.739 | 924.574 | 9428.898 | — | — | — |
| L7-1 | ja-JP | 2140.244 | 2682.703 | 836.583 | 982.256 | 10376.59 | — | — | — |
| L7-2 | en-US | -9261.468 | -6898.567 | 2835.699 | 3940.548 | 10430.844 | 375.089 | — | — |
| L7-2 | ja-JP | -9327.763 | -6913.707 | 2843.274 | 3983.535 | 10375.931 | 353.372 | — | — |
| L7-3 | en-US | 9550.649 | 10030.366 | 861.879 | 8883.098 | 10049.404 | — | 429.48 | — |
| L7-3 | ja-JP | 6388.613 | 6870.852 | 1106.169 | 1187.674 | 6883.207 | — | 269.901 | — |
| L7-4 | en-US | 1038.607 | 1840.689 | 1247.325 | 1486.274 | 4332.59 | — | — | — |
| L7-4 | ja-JP | 877.733 | 1648.031 | 1380.078 | 1413.303 | 4294.586 | — | — | — |
| L7-5 | en-US | 885.379 | 1609.371 | 997.941 | 1210.196 | 6259.089 | — | — | 65.465 |
| L7-5 | ja-JP | 1076.2 | 1665.212 | 1168.945 | 1282.978 | 6818.934 | — | — | 94.644 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
