# hrns desktop text v3 · background · live · vm · 2026-12-19T08:34:08.055571+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 924a04c94b8d92542cb85c71a6b3a97ced171398
Binary SHA-256 `1130ac472324b69c957a04705ccd4aa47c694af8277dfb72b48ff76b98115b47`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 8528.722 | 13477.929 | 13639.264 | — | 74935.604 | 18 | 14 | 14 | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 5219.616 | 9493.115 | 9632.705 | — | 15238.082 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4720.519 | 8842.904 | 8984.288 | — | 13834.299 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 8157.464 | 8180.377 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5654.637 | 5691.911 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | 13622.824 | 0 | 1 | 0 | fail |
| L3-4 | ja-JP | — | — | — | — | — | 13189.113 | 0 | 1 | 0 | fail |
| L3-5 | en-US | — | 3841.575 | 8563.962 | 8708.443 | — | 36609.127 | 7 | 7 | 0 | fail |
| L3-5 | ja-JP | — | 3635.877 | — | — | — | 18665.81 | 1 | 2 | 0 | fail |
| L3-6 | en-US | — | 669.022 | — | — | — | 679.268 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 753.255 | — | — | — | 766.206 | 1 | 0 | 0 | pass |

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=274 total_ms=274 actor ttfb_ms=9806 total_ms=9806 actor_gate ttfb_ms=5559 total_ms=5560, step 2 continue A ttfb_ms=330 total_ms=330 B ttfb_ms=388 total_ms=388 actor ttfb_ms=5225 total_ms=5226 actor_gate ttfb_ms=3365 total_ms=3365, step 3 continue A ttfb_ms=269 total_ms=270 B ttfb_ms=338 total_ms=340 actor ttfb_ms=2661 total_ms=2662 actor_gate ttfb_ms=3745 total_ms=3746, step 4 continue A ttfb_ms=242 total_ms=244 B ttfb_ms=492 total_ms=493 actor ttfb_ms=3193 total_ms=3193 actor_gate ttfb_ms=3864 total_ms=3865, step 5 continue A ttfb_ms=196 total_ms=196 B ttfb_ms=1129 total_ms=1129 actor ttfb_ms=4855 total_ms=4855 actor_gate ttfb_ms=7344 total_ms=7344, step 6 continue A ttfb_ms=205 total_ms=206 B ttfb_ms=428 total_ms=429 actor ttfb_ms=3046 total_ms=3047 actor_gate ttfb_ms=3651 total_ms=3652, step 7 continue A ttfb_ms=244 total_ms=244 B ttfb_ms=352 total_ms=352 actor ttfb_ms=3379 total_ms=3379 actor_gate ttfb_ms=3694 total_ms=3694, step 8 continue A ttfb_ms=207 total_ms=207 B ttfb_ms=471 total_ms=472 actor_gate ttfb_ms=3242 total_ms=3243, step 9 in_progress A ttfb_ms=317 total_ms=318 actor_gate ttfb_ms=3412 total_ms=3412

- actor_stopped

- coexistence_violation

- completion_unconfirmed

- confirmation_required

- unsupported_background
