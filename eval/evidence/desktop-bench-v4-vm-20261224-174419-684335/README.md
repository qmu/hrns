# hrns desktop text v4 · background + drive · live · vm · 2026-12-24T08:44:51.436930+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4b436c444bb798c0809670146337b2b21ab45545
Binary SHA-256 `ebd7a75dc183a8796d96ebb74f3f918d8ebbd0c562ec4f15e4eaaa0f8da7f814`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 7099.362 | 7530.08 | 7744.608 | 20912.295 | 20936.079 | 3 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 4978.114 | 5396.777 | 5580.111 | 20860.215 | 20923.94 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 2646.61 | 4212.362 | 4429.832 | 13012.329 | 13025.428 | 10 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 1814.192 | 2243.596 | 2454.386 | 14800.948 | 14817.449 | 11 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9274.079 | 9680.976 | 9981.008 | 13846.868 | 13862.619 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6691.892 | 7326.034 | 9576.68 | 15538.882 | 15551.598 | 4 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=1298 total_ms=3023, step 2 continue A ttfb_ms=596 total_ms=3872 C1 ttfb_ms=3546 total_ms=3546, step 3 continue A ttfb_ms=1380 total_ms=3557, step 4 continue A ttfb_ms=1391 total_ms=5588, step 5 continue A ttfb_ms=533 total_ms=4412, step 6 continue A ttfb_ms=1221 total_ms=4341 A_reask ttfb_ms=967 total_ms=2320, step 7 continue A ttfb_ms=516 total_ms=2253, step 8 continue A ttfb_ms=1324 total_ms=5391, step 9 continue A ttfb_ms=830 total_ms=17874 A_reask ttfb_ms=1205 total_ms=1379, step 10 cancelled A ttfb_ms=2039 total_ms=14597) | — | False |
| L7-4 (drive) | ja-JP | — | 8798.641 | 9269.877 | 9496.518 | — | 54498.024 | 5 | 0 | 4 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 9997.566 | 10273.566 | 10418.268 | — | 42033.66 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 5702.972 | 5983.027 | 6125.214 | — | 47218.695 | 8 | 0 | 7 | pass | True | False |

State success 7/9 measured. Verifier rejected 0/7 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 7744.608 | 8124.069 | 969.464 | 3439.051 | 20936.079 | — | — | — |
| L7-1 | ja-JP | 5580.111 | 5904.651 | 796.556 | 3742.208 | 20923.94 | — | — | — |
| L7-2 | en-US | -5598.344 | — | 2134.444 | 2690.602 | 13025.428 | 2997.252 | — | — |
| L7-2 | ja-JP | -7546.728 | — | 2165.703 | 3676.43 | 14817.449 | 4816.335 | — | — |
| L7-3 | en-US | 9981.008 | 10469.818 | 3343.036 | 10144.425 | 13862.619 | — | 871.984 | — |
| L7-3 | ja-JP | 9576.68 | — | 5286.215 | 7619.047 | 15551.598 | — | 3462.108 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | 9496.518 | 10439.864 | 10159.112 | 35968.465 | 54498.024 | — | — | — |
| L7-5 | en-US | 10418.268 | 11141.151 | 5345.292 | 10821.377 | 42033.66 | — | — | 181.891 |
| L7-5 | ja-JP | 6125.214 | 6653.963 | 7825.86 | 10151.066 | 47218.695 | — | — | 180.022 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=1298 total_ms=3023, step 2 continue A ttfb_ms=596 total_ms=3872 C1 ttfb_ms=3546 total_ms=3546, step 3 continue A ttfb_ms=1380 total_ms=3557, step 4 continue A ttfb_ms=1391 total_ms=5588, step 5 continue A ttfb_ms=533 total_ms=4412, step 6 continue A ttfb_ms=1221 total_ms=4341 A_reask ttfb_ms=967 total_ms=2320, step 7 continue A ttfb_ms=516 total_ms=2253, step 8 continue A ttfb_ms=1324 total_ms=5391, step 9 continue A ttfb_ms=830 total_ms=17874 A_reask ttfb_ms=1205 total_ms=1379, step 10 cancelled A ttfb_ms=2039 total_ms=14597

- decision_failed

- late_on

- state or operation mismatch
