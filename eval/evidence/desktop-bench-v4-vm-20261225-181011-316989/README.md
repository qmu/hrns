# hrns desktop text v4 · background + drive · live · vm · 2026-12-25T09:10:55.021553+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a505d9a09312e71992700290d88176f60fa03670
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 10457.755 | 11034.308 | 11324.609 | — | 20310.285 | 3 | 0 | 0 | fail (decision_failed) | False | False |
| L7-1 (background) | ja-JP | — | 6826.484 | 7243.156 | 7476.19 | — | 21400.42 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 3232.215 | 5510.954 | 5789.722 | 16439.277 | 16493.639 | 10 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 3015.784 | 5482.396 | 5738.721 | 17580.674 | 17599.512 | 10 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9424.704 | 9985.096 | 10281.575 | 14220.387 | 14239.777 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6161.953 | 6575.465 | 6802.739 | 11119.077 | 11131.354 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2694.126 | 6938.533 | 7240.809 | — | 38364.148 | 9 | 0 | 9 | fail (state or operation mismatch) | True | False |
| L7-4 (drive) | ja-JP | — | 4287.86 | 9637.568 | 9958.16 | — | 43383.638 | 9 | 0 | 9 | fail (completion_unconfirmed) | True | True |
| L7-5 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-5 en-US) step 1 continue A ttfb_ms=1614 total_ms=11297, step 2 continue A ttfb_ms=1303 total_ms=6592, step 3 continue A ttfb_ms=1092 total_ms=18185 A_reask ttfb_ms=876 total_ms=987, step 4 continue A ttfb_ms=733 total_ms=4718, step 5 continue A ttfb_ms=570 total_ms=16808 A_reask ttfb_ms=671 total_ms=671, step 6 continue A ttfb_ms=1365 total_ms=11115, step 7 in_progress pending A) | — | False |
| L7-5 (drive) | ja-JP | — | 8548.862 | 8819.544 | 8966.578 | — | 87982.043 | 9 | 0 | 8 | fail (abort_deadline_missed) | True | False |

State success 8/9 measured. Verifier rejected 1/8 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 11324.609 | 11734.136 | 1273.243 | 6794.689 | 20310.285 | — | — | — |
| L7-1 | ja-JP | 7476.19 | 7861.273 | 858.266 | 4255.378 | 21400.42 | — | — | — |
| L7-2 | en-US | -4296.848 | — | 2706.511 | 3532.399 | 16493.639 | 6407.069 | — | — |
| L7-2 | ja-JP | -4271.192 | — | 2721.978 | 3776.82 | 17599.512 | 7589.599 | — | — |
| L7-3 | en-US | 10281.575 | 10742.27 | 3455.278 | 10363.322 | 14239.777 | — | 1166.429 | — |
| L7-3 | ja-JP | 6802.739 | — | 3419.97 | 7321.261 | 11131.354 | — | 691.928 | — |
| L7-4 | en-US | 7240.809 | 8091.816 | 7791.836 | 13424.349 | 38364.148 | — | — | — |
| L7-4 | ja-JP | 9958.16 | 10984.035 | 10507.189 | 12866.576 | 43383.638 | — | — | — |
| L7-5 | en-US | — | — | — | — | — | — | — | — |
| L7-5 | ja-JP | 8966.578 | 9755.193 | 9605.825 | 25012.882 | 87982.043 | — | — | 601.945 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-5 en-US) step 1 continue A ttfb_ms=1614 total_ms=11297, step 2 continue A ttfb_ms=1303 total_ms=6592, step 3 continue A ttfb_ms=1092 total_ms=18185 A_reask ttfb_ms=876 total_ms=987, step 4 continue A ttfb_ms=733 total_ms=4718, step 5 continue A ttfb_ms=570 total_ms=16808 A_reask ttfb_ms=671 total_ms=671, step 6 continue A ttfb_ms=1365 total_ms=11115, step 7 in_progress pending A

- abort_deadline_missed

- completion_unconfirmed

- decision_failed

- state or operation mismatch
