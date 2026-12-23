# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T18:51:01.313314+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=947 total_ms=6051, step 2 continue A ttfb_ms=857 total_ms=2183, step 3 continue A ttfb_ms=1318 total_ms=6917, step 4 continue A ttfb_ms=947 total_ms=4008, step 5 continue A ttfb_ms=702 total_ms=7000, step 6 continue A ttfb_ms=536 total_ms=17977 A_reask ttfb_ms=942 total_ms=1117, step 7 continue A ttfb_ms=681 total_ms=8684, step 8 continue A ttfb_ms=841 total_ms=12808, step 9 continue A ttfb_ms=736 total_ms=9298, step 10 continue, step 11 continue, step 12 continue, step 13 continue, step 14 in_progress pending A) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 66231.876 | 10 | 0 | 3 | fail (decision_failed) | False | False |
| L7-2 (background) | en-US | — | 2269.462 | 24104.787 | 24243.413 | 49355.079 | 49368.843 | 13 | 6 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 1780.922 | 23122.123 | 23265.435 | 60278.281 | 60291.454 | 11 | 5 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 2336.132 | 2740.264 | 9291.42 | — | 9751.358 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 2716.212 | 3194.534 | 6350.666 | — | 6809.412 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 5560.824 | 6056.909 | 6322.045 | — | 67110.888 | 9 | 0 | 8 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | 2591.829 | 3098.036 | 3291.406 | — | 39908.716 | 6 | 0 | 5 | fail (confirmation_required) | False | False |
| L7-5 (drive) | en-US | — | 18824.032 | 19094.119 | 19237.663 | — | 72213.97 | 9 | 0 | 8 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 7111.669 | 7396.384 | 7539.54 | — | 60463.848 | 8 | 0 | 7 | pass | True | False |

State success 6/9 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | 4488.081 | 19539.341 | 66231.876 | — | — | — |
| L7-2 | en-US | 14233.332 | 23316.851 | 6423.661 | 14785.985 | 49368.843 | 39358.762 | — | — |
| L7-2 | ja-JP | 13218.087 | 26913.398 | 6443.437 | 26992.363 | 60291.454 | 50244.106 | — | — |
| L7-3 | en-US | 9291.42 | 9727.436 | 9396.067 | 9396.067 | 9751.358 | — | 170.515 | — |
| L7-3 | ja-JP | 6350.666 | 6776.375 | 6386.67 | 6386.67 | 6809.412 | — | 244.5 | — |
| L7-4 | en-US | 6322.045 | 7306.323 | 14832.232 | 20682.744 | 67110.888 | — | — | — |
| L7-4 | ja-JP | 3291.406 | 4028.506 | 13994.768 | 21837.479 | 39908.716 | — | — | — |
| L7-5 | en-US | 19237.663 | 20023.116 | 9782.704 | 19685.449 | 72213.97 | — | — | 188.353 |
| L7-5 | ja-JP | 7539.54 | 8261.143 | 7931.479 | 19518.492 | 60463.848 | — | — | 167.589 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=947 total_ms=6051, step 2 continue A ttfb_ms=857 total_ms=2183, step 3 continue A ttfb_ms=1318 total_ms=6917, step 4 continue A ttfb_ms=947 total_ms=4008, step 5 continue A ttfb_ms=702 total_ms=7000, step 6 continue A ttfb_ms=536 total_ms=17977 A_reask ttfb_ms=942 total_ms=1117, step 7 continue A ttfb_ms=681 total_ms=8684, step 8 continue A ttfb_ms=841 total_ms=12808, step 9 continue A ttfb_ms=736 total_ms=9298, step 10 continue, step 11 continue, step 12 continue, step 13 continue, step 14 in_progress pending A

- confirmation_required

- decision_failed

- state or operation mismatch
