# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T06:48:19.745737+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=1055 total_ms=4687, step 2 continue A ttfb_ms=1000 total_ms=5397, step 3 continue A ttfb_ms=691 total_ms=4643, step 4 continue A ttfb_ms=841 total_ms=5383, step 5 continue A ttfb_ms=798 total_ms=3988, step 6 continue A ttfb_ms=637 total_ms=15635, step 7 continue A ttfb_ms=587 total_ms=18778 A_reask ttfb_ms=555 total_ms=8296, step 8 continue A ttfb_ms=538 total_ms=12424, step 9 in_progress pending A) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | 28722.084 | 6 | 0 | 2 | fail (target_denied) | False | False |
| L7-2 (background) | en-US | — | 2982.689 | 26113.945 | 26272.83 | — | 30968.386 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-2 (background) | ja-JP | — | 2509.653 | 21518.686 | 21665.743 | — | 25898.438 | 7 | 3 | 3 | fail (completion_unconfirmed) | False | False |
| L7-3 (background) | en-US | — | 11394.414 | 11801.009 | 12091.569 | — | 12544.55 | 2 | 0 | 0 | fail (late_on) | False | False |
| L7-3 (background) | ja-JP | — | 10091.725 | 10495.473 | 10792.799 | — | 11408.931 | 3 | 0 | 0 | fail (late_on) | False | False |
| L7-4 (drive) | en-US | — | 3162.186 | 3636.916 | 3878.395 | — | 66813.343 | 7 | 0 | 7 | fail (decision_failed) | False | False |
| L7-4 (drive) | ja-JP | — | 4762.077 | 5271.078 | 5506.022 | — | 64747.967 | 6 | 0 | 6 | fail (decision_failed) | False | False |
| L7-5 (drive) | en-US | — | 12323.269 | 12840.883 | 13049.656 | — | 56838.436 | 4 | 0 | 4 | fail (decision_failed) | False | False |
| L7-5 (drive) | ja-JP | — | 12962.125 | 13231.57 | 13385.072 | — | 46190.16 | 4 | 0 | 4 | fail (decision_failed) | False | False |

State success 0/9 measured. Verifier rejected 0/0 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | 4048.722 | 8889.6 | 28722.084 | — | — | — |
| L7-2 | en-US | 16253.541 | — | 4077.671 | 12585.376 | 30968.386 | 20949.097 | — | — |
| L7-2 | ja-JP | 11624.976 | — | 3882.635 | 11756.286 | 25898.438 | 15857.671 | — | — |
| L7-3 | en-US | 12091.569 | 12526.265 | 3233.906 | 8932.538 | 12544.55 | — | 2977.853 | — |
| L7-3 | ja-JP | 10792.799 | 11391.26 | 3522.492 | 7488.355 | 11408.931 | — | 4676.368 | — |
| L7-4 | en-US | 3878.395 | — | 14752.801 | 39465.091 | 66813.343 | — | — | — |
| L7-4 | ja-JP | 5506.022 | 6340.635 | 18671.682 | 39669.05 | 64747.967 | — | — | — |
| L7-5 | en-US | 13049.656 | 13796.761 | 13419.543 | 33079.895 | 56838.436 | — | — | — |
| L7-5 | ja-JP | 13385.072 | 14135.075 | 13814.685 | 32017.506 | 46190.16 | — | — | — |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=1055 total_ms=4687, step 2 continue A ttfb_ms=1000 total_ms=5397, step 3 continue A ttfb_ms=691 total_ms=4643, step 4 continue A ttfb_ms=841 total_ms=5383, step 5 continue A ttfb_ms=798 total_ms=3988, step 6 continue A ttfb_ms=637 total_ms=15635, step 7 continue A ttfb_ms=587 total_ms=18778 A_reask ttfb_ms=555 total_ms=8296, step 8 continue A ttfb_ms=538 total_ms=12424, step 9 in_progress pending A

- completion_unconfirmed

- decision_failed

- late_on

- target_denied
