# hrns desktop text v4 · background + drive · live · vm · 2026-12-26T07:08:57.327455+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b8e1542dc6138361f73c6454c05df8e885f25774
Binary SHA-256 `746a01b65da414f3232663d04accb551d8d4e4c38d13329331fb277f87b60435`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 5040.627 | 5471.842 | 5665.807 | 19547.86 | 19592.127 | 3 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 5163.417 | 5580.656 | 5771.858 | 19583.913 | 19671.087 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 2528.827 | 3144.666 | 4905.775 | 16598.807 | 16652.111 | 11 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 4963.69 | 5451.63 | 5726.334 | 15509.498 | 15539.963 | 11 | 0 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9181.013 | 9584.252 | 9888.968 | 13953.228 | 13982.606 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6305.297 | 6710.642 | 6937.339 | 9997.842 | 10027.518 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 3622.025 | 6286.807 | 6770.12 | — | 23423.667 | 3 | 0 | 4 | fail (state or operation mismatch) | False | False |
| L7-4 (drive) | ja-JP | — | 3056.313 | 6170.387 | 6401.538 | — | 51981.158 | 9 | 0 | 10 | fail (state or operation mismatch) | True | False |
| L7-5 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-5 en-US) step 1 continue A ttfb_ms=609 total_ms=6407, step 2 continue A ttfb_ms=1617 total_ms=16316 A_reask ttfb_ms=1086 total_ms=1111, step 3 continue A ttfb_ms=1147 total_ms=17269 A_reask ttfb_ms=909 total_ms=909, step 4 continue A ttfb_ms=1132 total_ms=9485, step 5 continue A ttfb_ms=873 total_ms=15441 A_reask ttfb_ms=614 total_ms=662, step 6 cancelled A ttfb_ms=583 total_ms=16127) | — | False |
| L7-5 (drive) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-5 ja-JP) step 1 continue A ttfb_ms=1071 total_ms=6785, step 2 continue A ttfb_ms=1067 total_ms=12051, step 3 continue A ttfb_ms=644 total_ms=9262, step 4 continue A ttfb_ms=1047 total_ms=7194, step 5 continue A ttfb_ms=989 total_ms=8683, step 6 continue A ttfb_ms=651 total_ms=15694 A_reask ttfb_ms=1069 total_ms=1083, step 7 steer_pending A ttfb_ms=951 total_ms=16853 A_reask ttfb_ms=776 total_ms=819, step 8 cancelled C1 ttfb_ms=null total_ms=101) | — | False |

State success 7/8 measured. Verifier rejected 0/7 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 5665.807 | 5980.06 | 903.049 | 3485.792 | 19592.127 | — | — | — |
| L7-1 | ja-JP | 5771.858 | 6175.687 | 904.02 | 3942.038 | 19671.087 | — | — | — |
| L7-2 | en-US | -5118.311 | — | 2108.135 | 3439.857 | 16652.111 | 6628.025 | — | — |
| L7-2 | ja-JP | -4288.27 | — | 2352.451 | 2989.743 | 15539.963 | 5525.359 | — | — |
| L7-3 | en-US | 9888.968 | 10538.588 | 3369.192 | 10090.234 | 13982.606 | — | 774.841 | — |
| L7-3 | ja-JP | 6937.339 | — | 2550.106 | 6995.855 | 10027.518 | — | 831.034 | — |
| L7-4 | en-US | 6770.12 | 23342.105 | 22825.858 | 22825.858 | 23423.667 | — | — | — |
| L7-4 | ja-JP | 6401.538 | 7388.259 | 9301.408 | 35184.477 | 51981.158 | — | — | — |
| L7-5 | en-US | — | — | — | — | — | — | — | — |
| L7-5 | ja-JP | — | — | — | — | — | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-5 en-US) step 1 continue A ttfb_ms=609 total_ms=6407, step 2 continue A ttfb_ms=1617 total_ms=16316 A_reask ttfb_ms=1086 total_ms=1111, step 3 continue A ttfb_ms=1147 total_ms=17269 A_reask ttfb_ms=909 total_ms=909, step 4 continue A ttfb_ms=1132 total_ms=9485, step 5 continue A ttfb_ms=873 total_ms=15441 A_reask ttfb_ms=614 total_ms=662, step 6 cancelled A ttfb_ms=583 total_ms=16127

- TimeoutError during text or fixture wait (L7-5 ja-JP) step 1 continue A ttfb_ms=1071 total_ms=6785, step 2 continue A ttfb_ms=1067 total_ms=12051, step 3 continue A ttfb_ms=644 total_ms=9262, step 4 continue A ttfb_ms=1047 total_ms=7194, step 5 continue A ttfb_ms=989 total_ms=8683, step 6 continue A ttfb_ms=651 total_ms=15694 A_reask ttfb_ms=1069 total_ms=1083, step 7 steer_pending A ttfb_ms=951 total_ms=16853 A_reask ttfb_ms=776 total_ms=819, step 8 cancelled C1 ttfb_ms=null total_ms=101

- state or operation mismatch
