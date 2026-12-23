# hrns desktop text v4 · background · live · vm · 2026-12-23T16:33:01.702989+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-1 | ja-JP | — | 18991.827 | 19415.063 | 19584.267 | — | 70020.475 | 10 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 15224.407 | 15511.231 | 15666.771 | — | 27364.277 | 5 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 9054.484 | 9343.283 | 9495.212 | — | 23171.571 | 6 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 8481.088 | 8929.908 | 9070.169 | — | 36282.754 | 5 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 7608.671 | 8057.739 | 8194.025 | — | 56238.816 | 5 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 1684.362 | 3278.949 | 3450.384 | — | 13672.314 | 2 | 2 | 2 | fail | False | False |
| L5-4 | ja-JP | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-5 | en-US | — | 28841.422 | 29173.511 | 29338.983 | — | 38159.822 | 6 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 17054.237 | 17384.085 | 17528.243 | — | 51279.127 | 8 | 1 | 1 | fail | False | False |

State success 5/8 measured. Verifier rejected 0/5 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L5-1 en-US) step 1 continue A ttfb_ms=1288 total_ms=1600, step 2 continue A ttfb_ms=987 total_ms=2356, step 3 continue A ttfb_ms=814 total_ms=1616, step 4 continue A ttfb_ms=491 total_ms=1728, step 5 continue A ttfb_ms=467 total_ms=14531, step 6 continue A ttfb_ms=421 total_ms=19400 A_reask ttfb_ms=1158 total_ms=1914, step 7 continue, step 8 continue, step 9 continue, step 10 continue, step 11 continue, step 12 continue, step 13 continue B ttfb_ms=6675 total_ms=6678, step 14 continue A ttfb_ms=690 total_ms=17211 A_reask ttfb_ms=1041 total_ms=1164, step 15 continue A ttfb_ms=517 total_ms=5492, step 16 in_progress pending A

- TimeoutError during text or fixture wait (L5-4 ja-JP) step 1 continue A ttfb_ms=1136 total_ms=1695 actor_gate ttfb_ms=1189 total_ms=1189, step 2 continue A ttfb_ms=577 total_ms=2217 actor_gate ttfb_ms=16137 total_ms=16143 actor_gate_reask ttfb_ms=4519 total_ms=4524, step 3 continue A ttfb_ms=900 total_ms=1573 actor_gate ttfb_ms=3199 total_ms=3199, step 4 continue A ttfb_ms=1468 total_ms=9164 actor_gate ttfb_ms=1734 total_ms=1739, step 5 continue A ttfb_ms=806 total_ms=2047 actor_gate ttfb_ms=1665 total_ms=1670, step 6 continue A ttfb_ms=802 total_ms=3374 actor_gate ttfb_ms=1093 total_ms=1099, step 7 continue A ttfb_ms=1233 total_ms=1862 actor_gate ttfb_ms=2699 total_ms=2702, step 8 continue A ttfb_ms=688 total_ms=2877 actor_gate ttfb_ms=2656 total_ms=2662, step 9 continue A ttfb_ms=1455 total_ms=2434 actor_gate ttfb_ms=5151 total_ms=5152, step 10 continue A ttfb_ms=676 total_ms=6039 actor_gate ttfb_ms=1991 total_ms=1996, step 11 in_progress pending A

- confirmation_required

- mail_body_mismatched

- step_limit
