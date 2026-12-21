# hrns desktop text v3 · background · live · vm · 2026-12-21T12:28:12.392800+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e9db7dcef0981711c5114df4b980ef1fb8e7458e
Binary SHA-256 `e0a4213b25c003c287361c8935e0a9638b212589edd8f72493c553a99ec7329b`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 13154.317 | 15841.233 | — | — | 16073.365 | 3 | 4 | 0 | fail |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L5-2 | en-US | — | 9791.114 | 14917.057 | 15050.726 | — | 37041.084 | 7 | 10 | 0 | fail |
| L5-2 | ja-JP | — | 10097.444 | 14520.659 | 14668.405 | — | 35834.079 | 7 | 10 | 0 | fail |
| L5-3 | en-US | — | 5239.077 | 8526.808 | 8658.006 | — | 40197.077 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 6011.425 | 11168.349 | 11305.846 | — | 41211.991 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2498.939 | — | — | — | 5928.614 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 2767.917 | — | — | — | 5936.761 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 6247.036 | 9242.579 | 9378.093 | — | 28972.041 | 7 | 9 | 0 | pass |
| L5-5 | ja-JP | — | 5486.907 | 12086.614 | 12215.962 | — | 22237.666 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L5-1 ja-JP) step 1 continue A ttfb_ms=531 total_ms=533 actor ttfb_ms=1687 total_ms=1688, step 2 continue A ttfb_ms=184 total_ms=185 actor ttfb_ms=1443 total_ms=1443, step 3 continue A ttfb_ms=341 total_ms=342 B ttfb_ms=399 total_ms=400 actor ttfb_ms=1605 total_ms=1606 actor_gate ttfb_ms=2157 total_ms=2162, step 4 continue A ttfb_ms=302 total_ms=303 B ttfb_ms=212 total_ms=213 actor ttfb_ms=1319 total_ms=1320 actor_gate ttfb_ms=5787 total_ms=5788, step 5 continue A ttfb_ms=242 total_ms=244 B ttfb_ms=393 total_ms=395 actor ttfb_ms=1346 total_ms=1347 actor_gate ttfb_ms=2701 total_ms=2702, step 6 continue A ttfb_ms=190 total_ms=191 B ttfb_ms=225 total_ms=225 actor ttfb_ms=1314 total_ms=1314 actor_gate ttfb_ms=2284 total_ms=2286, step 7 continue A ttfb_ms=265 total_ms=265 B ttfb_ms=212 total_ms=212 actor ttfb_ms=1366 total_ms=1366 actor_gate ttfb_ms=1723 total_ms=1724, step 8 continue A ttfb_ms=203 total_ms=204 B ttfb_ms=241 total_ms=242 actor ttfb_ms=1704 total_ms=1705 actor_gate ttfb_ms=2118 total_ms=2118, step 9 continue A ttfb_ms=205 total_ms=205 B ttfb_ms=217 total_ms=217 actor ttfb_ms=1760 total_ms=1761 actor_gate ttfb_ms=4027 total_ms=4028, step 10 continue A ttfb_ms=299 total_ms=300 B ttfb_ms=444 total_ms=444 actor ttfb_ms=1856 total_ms=1856 actor_gate ttfb_ms=2624 total_ms=2624, step 11 continue A ttfb_ms=507 total_ms=508 B ttfb_ms=280 total_ms=281 actor ttfb_ms=1762 total_ms=1763 actor_gate ttfb_ms=5926 total_ms=5926, step 12 continue A ttfb_ms=324 total_ms=325 actor ttfb_ms=1761 total_ms=1761, step 13 continue A ttfb_ms=1155 total_ms=1155 actor ttfb_ms=1840 total_ms=1840 actor_gate ttfb_ms=4459 total_ms=4460, step 14 in_progress A ttfb_ms=347 total_ms=348 actor ttfb_ms=1621 total_ms=1621 actor_gate ttfb_ms=4092 total_ms=4093

- blocked_external

- completion_unconfirmed

- confirmation_required

- not_all_requests_checked

- unsupported_background
