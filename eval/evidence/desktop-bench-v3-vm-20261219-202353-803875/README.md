# hrns desktop text v3 · background · live · vm · 2026-12-19T11:27:01.668068+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ccd7924442c5e665ec36bc68bdfca5de7739d27c
Binary SHA-256 `2201c4cc5585078ff619e557640a3d971a272fc6b987c54cade909ede253610b`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | 5696.458 | 9672.548 | 9828.786 | — | 76491.367 | 16 | 15 | 12 | fail |
| L3-2 | en-US | — | 7545.496 | 12011.453 | 12164.622 | — | 16777.658 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4495.364 | 8361.029 | 8491.473 | — | 14401.52 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 6588.555 | 6601.583 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6021.068 | 6033.179 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 6627.024 | 6637.574 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 5847.919 | 5856.974 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 5117.706 | 9635.236 | 9777.12 | — | 26230.942 | 6 | 5 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 730.485 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 798.472 | — | — | — | 813.948 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 665.494 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=415 total_ms=415 actor ttfb_ms=6944 total_ms=6945 actor_gate ttfb_ms=5245 total_ms=5245, step 2 continue A ttfb_ms=205 total_ms=206 B ttfb_ms=189 total_ms=189 actor ttfb_ms=5390 total_ms=5390 actor_gate ttfb_ms=5879 total_ms=5879, step 3 continue A ttfb_ms=416 total_ms=416 B ttfb_ms=723 total_ms=723 actor_gate ttfb_ms=3251 total_ms=3253, step 4 continue A ttfb_ms=160 total_ms=161 B ttfb_ms=357 total_ms=357 actor_gate ttfb_ms=3606 total_ms=3607, step 5 continue A ttfb_ms=183 total_ms=184 B ttfb_ms=1148 total_ms=1149 actor ttfb_ms=2742 total_ms=2743 actor_gate ttfb_ms=3711 total_ms=3711, step 6 continue A ttfb_ms=325 total_ms=326 B ttfb_ms=696 total_ms=696 actor ttfb_ms=3849 total_ms=3849 actor_gate ttfb_ms=13567 total_ms=13568, step 7 continue A ttfb_ms=293 total_ms=293 B ttfb_ms=321 total_ms=321 actor ttfb_ms=3824 total_ms=3825 actor_gate ttfb_ms=4469 total_ms=4469, step 8 continue A ttfb_ms=186 total_ms=187 B ttfb_ms=367 total_ms=368 actor ttfb_ms=2981 total_ms=2982 actor_gate ttfb_ms=2740 total_ms=2741, step 9 in_progress A ttfb_ms=198 total_ms=199 pending actor

- confirmation_required

- effect_not_observed

- unsupported_background
