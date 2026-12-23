# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T12:16:38.952441+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=957 total_ms=5484, step 2 continue A ttfb_ms=892 total_ms=4390, step 3 continue A ttfb_ms=689 total_ms=4005, step 4 continue A ttfb_ms=473 total_ms=7805, step 5 continue A ttfb_ms=955 total_ms=10730 A_reask ttfb_ms=733 total_ms=9492, step 6 continue A ttfb_ms=795 total_ms=8418, step 7 continue A ttfb_ms=525 total_ms=9553, step 8 continue A ttfb_ms=777 total_ms=9977, step 9 continue, step 10 continue, step 11 continue, step 12 continue, step 13 continue A ttfb_ms=710 total_ms=6286, step 14 continue A ttfb_ms=456 total_ms=3357, step 15 continue, step 16 in_progress pending actor_gate) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1351 total_ms=3095, step 2 continue A ttfb_ms=958 total_ms=4710, step 3 continue A ttfb_ms=611 total_ms=2589, step 4 continue A ttfb_ms=647 total_ms=3890, step 5 continue A ttfb_ms=895 total_ms=6957, step 6 continue A ttfb_ms=1089 total_ms=11870, step 7 continue A ttfb_ms=506 total_ms=18270 A_reask ttfb_ms=573 total_ms=5456, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue A ttfb_ms=829 total_ms=4819, step 13 continue A ttfb_ms=841 total_ms=6874 A_reask ttfb_ms=851 total_ms=6031, step 14 continue A ttfb_ms=620 total_ms=4225, step 15 continue, step 16 in_progress actor_gate ttfb_ms=1160 total_ms=1161) | — | False |
| L7-2 (background) | en-US | — | 2137.256 | 18452.409 | 18600.36 | — | 69020.226 | 13 | 4 | 4 | fail (decision_failed) | False | False |
| L7-2 (background) | ja-JP | — | 2379.063 | 23042.744 | 23176.967 | — | 54958.534 | 12 | 3 | 3 | fail (target_denied) | False | False |
| L7-3 (background) | en-US | — | 3015.009 | 3422.404 | 9281.602 | — | 9789.923 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 3916.664 | 4325.64 | 6217.503 | — | 6684.171 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (unsupported_drive) | — | False |
| L7-4 (drive) | ja-JP | — | 15317.587 | 15877.189 | 16146.238 | — | 32762.988 | 3 | 0 | 2 | fail (invalid_target) | False | False |
| L7-5 (drive) | en-US | — | 10933.384 | 11198.274 | 11343.231 | — | 31050.466 | 4 | 0 | 4 | fail (confirmation_required) | False | False |
| L7-5 (drive) | ja-JP | — | 12648.042 | 12919.784 | 13068.704 | — | 51229.715 | 8 | 0 | 7 | pass | True | False |

State success 3/7 measured. Verifier rejected 0/3 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | — | — | — | — | — | — |
| L7-2 | en-US | 8575.381 | — | 6858.328 | 36329.2 | 69020.226 | 58995.247 | — | — |
| L7-2 | ja-JP | 13172.798 | 24677.688 | 3640.293 | 21514.972 | 54958.534 | 44954.365 | — | — |
| L7-3 | en-US | 9281.602 | 9757.808 | 9411.449 | 9411.449 | 9789.923 | — | 163.607 | — |
| L7-3 | ja-JP | 6217.503 | 6660.182 | 6324.331 | 6324.331 | 6684.171 | — | 103.751 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | 16146.238 | 17144.28 | 15592.195 | 16879.188 | 32762.988 | — | — | — |
| L7-5 | en-US | 11343.231 | 12074.507 | 4286.844 | 11668.853 | 31050.466 | — | — | — |
| L7-5 | ja-JP | 13068.704 | 13617.231 | 6467.064 | 13513.184 | 51229.715 | — | — | 157.537 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=957 total_ms=5484, step 2 continue A ttfb_ms=892 total_ms=4390, step 3 continue A ttfb_ms=689 total_ms=4005, step 4 continue A ttfb_ms=473 total_ms=7805, step 5 continue A ttfb_ms=955 total_ms=10730 A_reask ttfb_ms=733 total_ms=9492, step 6 continue A ttfb_ms=795 total_ms=8418, step 7 continue A ttfb_ms=525 total_ms=9553, step 8 continue A ttfb_ms=777 total_ms=9977, step 9 continue, step 10 continue, step 11 continue, step 12 continue, step 13 continue A ttfb_ms=710 total_ms=6286, step 14 continue A ttfb_ms=456 total_ms=3357, step 15 continue, step 16 in_progress pending actor_gate

- TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1351 total_ms=3095, step 2 continue A ttfb_ms=958 total_ms=4710, step 3 continue A ttfb_ms=611 total_ms=2589, step 4 continue A ttfb_ms=647 total_ms=3890, step 5 continue A ttfb_ms=895 total_ms=6957, step 6 continue A ttfb_ms=1089 total_ms=11870, step 7 continue A ttfb_ms=506 total_ms=18270 A_reask ttfb_ms=573 total_ms=5456, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue A ttfb_ms=829 total_ms=4819, step 13 continue A ttfb_ms=841 total_ms=6874 A_reask ttfb_ms=851 total_ms=6031, step 14 continue A ttfb_ms=620 total_ms=4225, step 15 continue, step 16 in_progress actor_gate ttfb_ms=1160 total_ms=1161

- confirmation_required

- decision_failed

- invalid_target

- target_denied

- unsupported_drive
