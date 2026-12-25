# hrns desktop text v4 · background + drive · live · vm · 2026-12-25T17:03:28.473213+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bf990af555dc7aadc6537ebcafda4c3c7f964a1
Binary SHA-256 `ed69e0dad7a83cce1b1919bc314f693fe181ef0dd9fd47f5a75e3a99eded3e6e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 7050.105 | 7483.688 | 7722.114 | — | 25495.666 | 3 | 0 | 0 | pass | True | False |
| L7-1 (background) | ja-JP | — | 9068.449 | 9526.106 | 9972.299 | — | 27803.345 | 4 | 0 | 0 | pass | True | False |
| L7-2 (background) | en-US | — | 2835.306 | 5781.053 | 6566.533 | 18348.277 | 18361.677 | 9 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 5306.075 | 5932.318 | 6952.572 | 19969.571 | 19987.359 | 10 | 0 | 3 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 9200.798 | 9773.917 | 10302.256 | 15693.577 | 15716.1 | 3 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6352.84 | 6777.417 | 7258.472 | 10779.882 | 10796.643 | 3 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 3294.391 | 7633.753 | 7952.226 | — | 21676.854 | 5 | 0 | 4 | fail (overlay_draw_timeout) | False | False |
| L7-4 (drive) | ja-JP | — | 4441.403 | 7714.939 | 7963.603 | — | 67191.628 | 11 | 0 | 12 | fail (completion_unconfirmed) | True | True |
| L7-5 (drive) | en-US | — | 6829.719 | 7509.726 | 7724.985 | — | 77029.126 | 9 | 0 | 8 | pass | True | False |
| L7-5 (drive) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-5 ja-JP) step 1 continue A ttfb_ms=790 total_ms=9041, step 2 continue A ttfb_ms=838 total_ms=2342, step 3 continue A ttfb_ms=691 total_ms=14971, step 4 continue A ttfb_ms=1020 total_ms=11019, step 5 continue A ttfb_ms=561 total_ms=1610, step 6 continue A ttfb_ms=1331 total_ms=19636 A_reask ttfb_ms=539 total_ms=556, step 7 continue A ttfb_ms=576 total_ms=4229, step 8 cancelled A ttfb_ms=563 total_ms=3622) | — | False |

State success 8/9 measured. Verifier rejected 1/8 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 7722.114 | 8594.213 | 1635.899 | 4294.768 | 25495.666 | — | — | — |
| L7-1 | ja-JP | 9972.299 | 10617.169 | 1308.073 | 5397.081 | 27803.345 | — | — | — |
| L7-2 | en-US | -3473.099 | — | 3462.225 | 4476.219 | 18361.677 | 8322.045 | — | — |
| L7-2 | ja-JP | -3077.415 | — | 3128.937 | 4357.54 | 19987.359 | 9957.372 | — | — |
| L7-3 | en-US | 10302.256 | 11221.058 | 4431.334 | 10809.714 | 15716.1 | — | 1181.713 | — |
| L7-3 | ja-JP | 7258.472 | — | 2858.799 | 6974.095 | 10796.643 | — | 1141.857 | — |
| L7-4 | en-US | 7952.226 | 9554.637 | 9100.689 | 12071.213 | 21676.854 | — | — | — |
| L7-4 | ja-JP | 7963.603 | 9096.781 | 8683.316 | 35023.214 | 67191.628 | — | — | — |
| L7-5 | en-US | 7724.985 | 8416.19 | 11379.28 | 20013.915 | 77029.126 | — | — | 233.045 |
| L7-5 | ja-JP | — | — | — | — | — | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-5 ja-JP) step 1 continue A ttfb_ms=790 total_ms=9041, step 2 continue A ttfb_ms=838 total_ms=2342, step 3 continue A ttfb_ms=691 total_ms=14971, step 4 continue A ttfb_ms=1020 total_ms=11019, step 5 continue A ttfb_ms=561 total_ms=1610, step 6 continue A ttfb_ms=1331 total_ms=19636 A_reask ttfb_ms=539 total_ms=556, step 7 continue A ttfb_ms=576 total_ms=4229, step 8 cancelled A ttfb_ms=563 total_ms=3622

- completion_unconfirmed

- overlay_draw_timeout

- state or operation mismatch
