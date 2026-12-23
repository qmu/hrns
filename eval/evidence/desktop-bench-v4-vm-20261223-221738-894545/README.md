# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T13:18:09.140255+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 77ca7428bb9cd125dfc5b9adb436ca12829865c7
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=863 total_ms=3392, step 2 continue A ttfb_ms=905 total_ms=5587 A_reask ttfb_ms=790 total_ms=2352, step 3 continue A ttfb_ms=747 total_ms=5320, step 4 continue A ttfb_ms=932 total_ms=4703, step 5 continue A ttfb_ms=505 total_ms=7804, step 6 continue A ttfb_ms=636 total_ms=11019, step 7 continue A ttfb_ms=838 total_ms=9588, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue A ttfb_ms=1005 total_ms=7140, step 13 continue A ttfb_ms=693 total_ms=3617, step 14 continue, step 15 in_progress B ttfb_ms=17936 total_ms=17937 actor_gate ttfb_ms=1470 total_ms=1471 pending B_reask) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1436 total_ms=6196, step 2 continue A ttfb_ms=811 total_ms=4467, step 3 continue A ttfb_ms=942 total_ms=3749, step 4 continue A ttfb_ms=1199 total_ms=3438, step 5 continue A ttfb_ms=917 total_ms=16969, step 6 continue A ttfb_ms=795 total_ms=10757, step 7 continue, step 8 continue, step 9 continue, step 10 continue, step 11 continue A ttfb_ms=530 total_ms=6354, step 12 continue A ttfb_ms=962 total_ms=7357, step 13 continue, step 14 in_progress B ttfb_ms=19760 total_ms=19760 actor_gate ttfb_ms=1295 total_ms=1295 pending B_reask) | — | False |
| L7-2 (background) | en-US | — | 2508.228 | 22330.526 | 22481.056 | 43734.243 | 43746.56 | 11 | 5 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 2447.412 | 20871.666 | 21010.149 | — | 63725.855 | 13 | 5 | 5 | fail (completion_unconfirmed) | False | False |
| L7-3 (background) | en-US | — | 1414.57 | 1823.888 | 9371.208 | — | 9839.382 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 2256.991 | 2666.016 | 6297.116 | — | 6769.042 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2254.014 | 2733.124 | 2951.675 | — | 44537.45 | 5 | 0 | 4 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | 5741.81 | 6254.787 | 6476.869 | — | 53777.488 | 6 | 0 | 5 | fail (confirmation_required) | False | False |
| L7-5 (drive) | en-US | — | 10396.571 | 10669.754 | 10813.608 | — | 46420.721 | 7 | 0 | 6 | fail (unsupported_drive) | — | False |
| L7-5 (drive) | ja-JP | — | 7330.766 | 7613.243 | 7761.232 | — | 43096.824 | 7 | 0 | 6 | pass | True | False |

State success 4/7 measured. Verifier rejected 0/4 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | — | — | — | — | — | — |
| L7-2 | en-US | 12464.407 | 16979.179 | 5334.359 | 15272.865 | 43746.56 | 33729.911 | — | — |
| L7-2 | ja-JP | 10968.119 | 32520.929 | 5552.675 | 28652.21 | 63725.855 | 53683.825 | — | — |
| L7-3 | en-US | 9371.208 | 9813.39 | 9477.063 | 9477.063 | 9839.382 | — | 261.974 | — |
| L7-3 | ja-JP | 6297.116 | 6742.269 | 6403.093 | 6403.093 | 6769.042 | — | 183.188 | — |
| L7-4 | en-US | 2951.675 | 3854.033 | 8266.702 | 32348.643 | 44537.45 | — | — | — |
| L7-4 | ja-JP | 6476.869 | 7402.599 | 7075.432 | 22300.317 | 53777.488 | — | — | — |
| L7-5 | en-US | 10813.608 | 11339.861 | 5811.518 | 12981.896 | 46420.721 | — | — | 171.039 |
| L7-5 | ja-JP | 7761.232 | 8286.957 | 7468.393 | 10306.259 | 43096.824 | — | — | 156.562 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=863 total_ms=3392, step 2 continue A ttfb_ms=905 total_ms=5587 A_reask ttfb_ms=790 total_ms=2352, step 3 continue A ttfb_ms=747 total_ms=5320, step 4 continue A ttfb_ms=932 total_ms=4703, step 5 continue A ttfb_ms=505 total_ms=7804, step 6 continue A ttfb_ms=636 total_ms=11019, step 7 continue A ttfb_ms=838 total_ms=9588, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue A ttfb_ms=1005 total_ms=7140, step 13 continue A ttfb_ms=693 total_ms=3617, step 14 continue, step 15 in_progress B ttfb_ms=17936 total_ms=17937 actor_gate ttfb_ms=1470 total_ms=1471 pending B_reask

- TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1436 total_ms=6196, step 2 continue A ttfb_ms=811 total_ms=4467, step 3 continue A ttfb_ms=942 total_ms=3749, step 4 continue A ttfb_ms=1199 total_ms=3438, step 5 continue A ttfb_ms=917 total_ms=16969, step 6 continue A ttfb_ms=795 total_ms=10757, step 7 continue, step 8 continue, step 9 continue, step 10 continue, step 11 continue A ttfb_ms=530 total_ms=6354, step 12 continue A ttfb_ms=962 total_ms=7357, step 13 continue, step 14 in_progress B ttfb_ms=19760 total_ms=19760 actor_gate ttfb_ms=1295 total_ms=1295 pending B_reask

- completion_unconfirmed

- confirmation_required

- decision_failed

- state or operation mismatch

- unsupported_drive
