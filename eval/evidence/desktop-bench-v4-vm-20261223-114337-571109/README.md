# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T02:44:12.357990+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 196b8dd04a4c7ba14cc46b40706f3b3868f279f4
Binary SHA-256 `f101091bad9c6ffff800f1e2b7ee965a733cddb76638c027aac9757a0d016684`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 35605.353 | 36255.964 | 36816.061 | — | 54821.701 | 6 | 0 | 1 | fail (decision_unavailable) | False | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1022 total_ms=9002, step 2 continue A ttfb_ms=1284 total_ms=3692, step 3 continue A ttfb_ms=1041 total_ms=11714, step 4 continue A ttfb_ms=966 total_ms=11966, step 5 continue A ttfb_ms=862 total_ms=6828, step 6 continue A ttfb_ms=1103 total_ms=10557, step 7 continue A ttfb_ms=923 total_ms=14651, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue A ttfb_ms=853 total_ms=4888, step 13 in_progress pending A) | — | False |
| L7-2 (background) | en-US | — | 2817.739 | 24204.566 | 24344.363 | — | 28477.943 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-2 (background) | ja-JP | — | 2539.079 | 30418.882 | 30563.07 | — | 35363.276 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-3 (background) | en-US | — | 2716.594 | 3121.176 | 9278.148 | — | 9553.319 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 8524.52 | 8928.704 | 9230.428 | — | 9537.999 | 2 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | 6407.181 | 6885.806 | 7120.949 | — | 18143.148 | 2 | 0 | 3 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 16843.367 | 1 | 0 | 1 | fail (decision_unavailable) | False | False |
| L7-5 (drive) | en-US | — | — | — | — | — | 15983.321 | 1 | 0 | 1 | fail (unsupported_drive) | — | False |
| L7-5 (drive) | ja-JP | — | — | — | — | — | 11268.712 | 1 | 0 | 1 | fail (decision_failed) | False | False |

State success 1/8 measured. Verifier rejected 0/1 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 36816.061 | 38004.091 | 6409.268 | 16777.918 | 54821.701 | — | — | — |
| L7-1 | ja-JP | — | — | — | — | — | — | — | — |
| L7-2 | en-US | 14317.728 | — | 4164.972 | 13015.346 | 28477.943 | 18451.308 | — | — |
| L7-2 | ja-JP | 20527.909 | — | 4185.398 | 19629.003 | 35363.276 | 25328.115 | — | — |
| L7-3 | en-US | 9278.148 | 9521.833 | 9107.54 | 9107.54 | 9553.319 | — | 161.476 | — |
| L7-3 | ja-JP | 9230.428 | 9481.585 | 3134.456 | 5899.579 | 9537.999 | — | 3112.458 | — |
| L7-4 | en-US | 7120.949 | — | 17671.476 | 17671.476 | 18143.148 | — | — | — |
| L7-4 | ja-JP | — | — | 16567.808 | 16567.808 | 16843.367 | — | — | — |
| L7-5 | en-US | — | — | 15622.513 | 15622.513 | 15983.321 | — | — | — |
| L7-5 | ja-JP | — | — | 10891.067 | 10891.067 | 11268.712 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1022 total_ms=9002, step 2 continue A ttfb_ms=1284 total_ms=3692, step 3 continue A ttfb_ms=1041 total_ms=11714, step 4 continue A ttfb_ms=966 total_ms=11966, step 5 continue A ttfb_ms=862 total_ms=6828, step 6 continue A ttfb_ms=1103 total_ms=10557, step 7 continue A ttfb_ms=923 total_ms=14651, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue A ttfb_ms=853 total_ms=4888, step 13 in_progress pending A

- completion_unconfirmed

- decision_failed

- decision_unavailable

- late_on

- unsupported_drive
