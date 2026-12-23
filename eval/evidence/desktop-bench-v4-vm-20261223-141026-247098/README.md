# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T05:10:57.889195+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision dd641f0223070661645c22514a68be1a89ccc524
Binary SHA-256 `d2f1dd191b43a393051f38979ad9f4a24f6a3233a0cb164510d7c5027c623751`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=1448 total_ms=6478, step 2 continue A ttfb_ms=1491 total_ms=8317, step 3 continue A ttfb_ms=748 total_ms=7884, step 4 continue A ttfb_ms=968 total_ms=2896, step 5 continue A ttfb_ms=759 total_ms=14258, step 6 continue A ttfb_ms=716 total_ms=18171 A_reask ttfb_ms=472 total_ms=8394, step 7 in_progress A ttfb_ms=474 total_ms=16339 pending A_reask) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=681 total_ms=6661 A_reask ttfb_ms=1518 total_ms=4227, step 2 continue A ttfb_ms=1166 total_ms=11279 A_reask ttfb_ms=641 total_ms=2637, step 3 continue A ttfb_ms=853 total_ms=4098, step 4 continue A ttfb_ms=914 total_ms=5420, step 5 continue A ttfb_ms=555 total_ms=6008, step 6 continue A ttfb_ms=738 total_ms=13042, step 7 continue A ttfb_ms=522 total_ms=16466 A_reask ttfb_ms=898 total_ms=9798, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 in_progress pending A) | — | False |
| L7-2 (background) | en-US | — | 1766.628 | 25021.118 | 25158.925 | — | 29450.104 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-2 (background) | ja-JP | — | 1936.946 | 23341.719 | 23479.191 | — | 30316.198 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-3 (background) | en-US | — | 5072.742 | 5475.62 | 9251.277 | — | 9698.201 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 3892.049 | 4297.838 | 6346.218 | — | 6791.536 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 2853.618 | 3315.816 | 3518.952 | — | 61388.337 | 6 | 0 | 8 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-4 ja-JP) step 1 continue A ttfb_ms=1098 total_ms=8352 B ttfb_ms=18321 total_ms=18322 B_reask ttfb_ms=6425 total_ms=6426, step 2 continue A ttfb_ms=1380 total_ms=3752 B ttfb_ms=17217 total_ms=17219 B_reask ttfb_ms=9827 total_ms=9827 C1 ttfb_ms=3775 total_ms=3775, step 3 cancelled A ttfb_ms=1228 total_ms=19999) | — | False |
| L7-5 (drive) | en-US | — | 17093.089 | 17526.211 | 17779.627 | — | 59794.593 | 4 | 0 | 5 | fail (decision_failed) | False | False |
| L7-5 (drive) | ja-JP | — | 14071.246 | 14344.51 | 14491.757 | — | 82721.924 | 6 | 0 | 8 | fail (decision_failed) | False | False |

State success 2/7 measured. Verifier rejected 0/2 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | — | — | — | — | — | — |
| L7-2 | en-US | 15126.065 | — | 3739.959 | 13257.564 | 29450.104 | 19417.244 | — | — |
| L7-2 | ja-JP | 13452.799 | — | 6305.427 | 13928.425 | 30316.198 | 20289.806 | — | — |
| L7-3 | en-US | 9251.277 | 9681.262 | 9366.798 | 9366.798 | 9698.201 | — | 139.577 | — |
| L7-3 | ja-JP | 6346.218 | 6777.932 | 6515.482 | 6515.482 | 6791.536 | — | 243.482 | — |
| L7-4 | en-US | 3518.952 | — | 9450.381 | 51634.982 | 61388.337 | — | — | — |
| L7-4 | ja-JP | — | — | — | — | — | — | — | — |
| L7-5 | en-US | 17779.627 | 25635.854 | 25240.272 | 34125.135 | 59794.593 | — | — | — |
| L7-5 | ja-JP | 14491.757 | 26707.669 | 26375.862 | 30966.789 | 82721.924 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=1448 total_ms=6478, step 2 continue A ttfb_ms=1491 total_ms=8317, step 3 continue A ttfb_ms=748 total_ms=7884, step 4 continue A ttfb_ms=968 total_ms=2896, step 5 continue A ttfb_ms=759 total_ms=14258, step 6 continue A ttfb_ms=716 total_ms=18171 A_reask ttfb_ms=472 total_ms=8394, step 7 in_progress A ttfb_ms=474 total_ms=16339 pending A_reask

- TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=681 total_ms=6661 A_reask ttfb_ms=1518 total_ms=4227, step 2 continue A ttfb_ms=1166 total_ms=11279 A_reask ttfb_ms=641 total_ms=2637, step 3 continue A ttfb_ms=853 total_ms=4098, step 4 continue A ttfb_ms=914 total_ms=5420, step 5 continue A ttfb_ms=555 total_ms=6008, step 6 continue A ttfb_ms=738 total_ms=13042, step 7 continue A ttfb_ms=522 total_ms=16466 A_reask ttfb_ms=898 total_ms=9798, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 in_progress pending A

- TimeoutError during text or fixture wait (L7-4 ja-JP) step 1 continue A ttfb_ms=1098 total_ms=8352 B ttfb_ms=18321 total_ms=18322 B_reask ttfb_ms=6425 total_ms=6426, step 2 continue A ttfb_ms=1380 total_ms=3752 B ttfb_ms=17217 total_ms=17219 B_reask ttfb_ms=9827 total_ms=9827 C1 ttfb_ms=3775 total_ms=3775, step 3 cancelled A ttfb_ms=1228 total_ms=19999

- completion_unconfirmed

- decision_failed
