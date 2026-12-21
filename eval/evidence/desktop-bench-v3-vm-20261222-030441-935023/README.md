# hrns desktop text v3 · background · live · vm · 2026-12-21T18:08:00.017988+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1cef356a7e21843972098e2d5e43395446c947eb
Binary SHA-256 `eedac034527c041bc43f2cecd7ebff93bd71500db98f1d394501e8ae67c98911`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L5-1 | ja-JP | — | 7152.173 | 12203.294 | 12403.682 | — | 64191.813 | 19 | 20 | 0 | fail |
| L5-2 | en-US | — | 8645.023 | 11605.876 | 11742.076 | — | 37308.605 | 10 | 10 | 0 | pass |
| L5-2 | ja-JP | — | 8103.477 | 12901.578 | 13029.839 | — | 35009.02 | 8 | 10 | 0 | pass |
| L5-3 | en-US | — | 4748.407 | 9919.713 | 10065.057 | — | 19355.048 | 3 | 5 | 0 | fail |
| L5-3 | ja-JP | — | 7328.836 | 11206.518 | 11358.357 | — | 36806.546 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2750.148 | — | — | — | 6390.11 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 2941.609 | — | — | — | 6995.758 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L5-5 | ja-JP | — | — | — | — | — | — | — | — | — | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L5-1 en-US) step 1 continue A ttfb_ms=283 total_ms=284 actor ttfb_ms=1447 total_ms=1448, step 2 continue A ttfb_ms=213 total_ms=214 actor ttfb_ms=1404 total_ms=1405, step 3 continue A ttfb_ms=194 total_ms=195 B ttfb_ms=387 total_ms=387 actor ttfb_ms=1529 total_ms=1529 actor_gate ttfb_ms=3197 total_ms=3197, step 4 continue A ttfb_ms=173 total_ms=173 B ttfb_ms=206 total_ms=207 actor ttfb_ms=1397 total_ms=1398 actor_gate ttfb_ms=2261 total_ms=2262, step 5 continue A ttfb_ms=157 total_ms=157 B ttfb_ms=317 total_ms=317 actor ttfb_ms=1340 total_ms=1341 actor_gate ttfb_ms=3472 total_ms=3472, step 6 continue A ttfb_ms=491 total_ms=491 B ttfb_ms=402 total_ms=403 actor ttfb_ms=1255 total_ms=1255 actor_gate ttfb_ms=3233 total_ms=3233, step 7 continue A ttfb_ms=411 total_ms=411 B ttfb_ms=344 total_ms=344 actor ttfb_ms=1395 total_ms=1395 actor_gate ttfb_ms=2420 total_ms=2421, step 8 continue A ttfb_ms=371 total_ms=372 B ttfb_ms=595 total_ms=595 actor ttfb_ms=1973 total_ms=1974 actor_gate ttfb_ms=2457 total_ms=2458, step 9 continue A ttfb_ms=254 total_ms=255 B ttfb_ms=252 total_ms=253 actor ttfb_ms=1284 total_ms=1286 actor_gate ttfb_ms=4631 total_ms=4631, step 10 continue A ttfb_ms=218 total_ms=219 B ttfb_ms=258 total_ms=259 actor ttfb_ms=1654 total_ms=1655 actor_gate ttfb_ms=6008 total_ms=6009, step 11 continue A ttfb_ms=350 total_ms=350 B ttfb_ms=325 total_ms=326 actor ttfb_ms=1775 total_ms=1776 actor_gate ttfb_ms=2529 total_ms=2530, step 12 continue A ttfb_ms=317 total_ms=318 actor ttfb_ms=1413 total_ms=1414, step 13 continue A ttfb_ms=177 total_ms=177 actor ttfb_ms=1645 total_ms=1645 actor_gate ttfb_ms=6064 total_ms=6064, step 14 in_progress A ttfb_ms=180 total_ms=180 actor ttfb_ms=2089 total_ms=2090 actor_gate ttfb_ms=6081 total_ms=6082

- TimeoutError during text or fixture wait (L5-5 en-US) step 1 continue A ttfb_ms=409 total_ms=410 actor ttfb_ms=1494 total_ms=1494, step 2 continue A ttfb_ms=120 total_ms=121 actor ttfb_ms=1462 total_ms=1463, step 3 continue A ttfb_ms=359 total_ms=359 actor ttfb_ms=1251 total_ms=1251 actor_gate ttfb_ms=3655 total_ms=3655, step 4 continue A ttfb_ms=246 total_ms=246 B ttfb_ms=189 total_ms=190 actor ttfb_ms=5554 total_ms=5554 actor_gate ttfb_ms=4455 total_ms=4456, step 5 continue A ttfb_ms=160 total_ms=161 actor ttfb_ms=6152 total_ms=6152 actor_gate ttfb_ms=2794 total_ms=2794, step 6 overlay_draw_timeout A ttfb_ms=409 total_ms=409 actor ttfb_ms=2782 total_ms=2782 actor_gate ttfb_ms=4741 total_ms=4741

- completion_unconfirmed

- not_all_requests_checked

- overlay_draw_timeout

- unsupported_background
