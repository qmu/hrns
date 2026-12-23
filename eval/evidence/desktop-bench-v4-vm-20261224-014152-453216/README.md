# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T16:42:22.236721+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | 2873.021 | 1 | 0 | 1 | fail (target_denied) | False | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 58414.195 | 9 | 0 | 3 | fail (decision_failed) | False | False |
| L7-2 (background) | en-US | — | 2333.352 | — | — | — | 17668.029 | 6 | 2 | 2 | fail (confirmation_required) | False | False |
| L7-2 (background) | ja-JP | — | 3751.353 | 23788.15 | 23935.859 | 70339.93 | 70353.305 | 13 | 5 | 4 | fail (state or operation mismatch) | True | False |
| L7-3 (background) | en-US | — | 1923.288 | 2327.457 | 9234.783 | — | 9741.302 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 2267.611 | 2672.575 | 6262.065 | — | 6739.081 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=1261 total_ms=2924 A_reask ttfb_ms=615 total_ms=1901, step 2 continue A ttfb_ms=999 total_ms=2782 C1 ttfb_ms=2765 total_ms=2766, step 3 continue A ttfb_ms=1416 total_ms=19198 A_reask ttfb_ms=519 total_ms=668, step 4 continue A ttfb_ms=1335 total_ms=6495, step 5 continue A ttfb_ms=1116 total_ms=7954, step 6 continue A ttfb_ms=774 total_ms=19042 A_reask ttfb_ms=744 total_ms=941, step 7 cancelled A ttfb_ms=990 total_ms=19084) | — | False |
| L7-4 (drive) | ja-JP | — | 12598.774 | 13162.679 | 13396.974 | — | 42665.091 | 5 | 0 | 4 | fail (invalid_target) | False | False |
| L7-5 (drive) | en-US | — | 12159.411 | 12442.477 | 12591.643 | — | 34106.326 | 4 | 0 | 4 | fail (confirmation_required) | False | False |
| L7-5 (drive) | ja-JP | — | 7359.794 | 7630.33 | 7783.602 | — | 54326.272 | 8 | 0 | 7 | pass | True | False |

State success 4/9 measured. Verifier rejected 0/4 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | 2378.355 | 2378.355 | 2873.021 | — | — | — |
| L7-1 | ja-JP | — | — | 4883.823 | 16210.606 | 58414.195 | — | — | — |
| L7-2 | en-US | — | — | 6479.368 | 7697.341 | 17668.029 | 7644.427 | — | — |
| L7-2 | ja-JP | 13902.152 | 41062.463 | 6542.748 | 39581.455 | 70353.305 | 60319.598 | — | — |
| L7-3 | en-US | 9234.783 | 9722.526 | 9425.338 | 9425.338 | 9741.302 | — | 121.581 | — |
| L7-3 | ja-JP | 6262.065 | 6723.041 | 6479.934 | 6479.934 | 6739.081 | — | 146.241 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | 13396.974 | 14322.675 | 14059.403 | 20677.586 | 42665.091 | — | — | — |
| L7-5 | en-US | 12591.643 | 13129.577 | 12739.456 | 15598.501 | 34106.326 | — | — | — |
| L7-5 | ja-JP | 7783.602 | 8328.944 | 6424.477 | 20348.71 | 54326.272 | — | — | 176.754 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=1261 total_ms=2924 A_reask ttfb_ms=615 total_ms=1901, step 2 continue A ttfb_ms=999 total_ms=2782 C1 ttfb_ms=2765 total_ms=2766, step 3 continue A ttfb_ms=1416 total_ms=19198 A_reask ttfb_ms=519 total_ms=668, step 4 continue A ttfb_ms=1335 total_ms=6495, step 5 continue A ttfb_ms=1116 total_ms=7954, step 6 continue A ttfb_ms=774 total_ms=19042 A_reask ttfb_ms=744 total_ms=941, step 7 cancelled A ttfb_ms=990 total_ms=19084

- confirmation_required

- decision_failed

- invalid_target

- state or operation mismatch

- target_denied
