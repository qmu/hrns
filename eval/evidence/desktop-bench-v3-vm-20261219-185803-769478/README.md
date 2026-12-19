# hrns desktop text v3 · background · live · vm · 2026-12-19T10:00:51.607572+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b9889ae1b74b947ff7d54a25c69ce546c930cc27
Binary SHA-256 `095fa636a3043664991664106129f2230682e4251abb0d4988d6343b00409aa0`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 6917.693 | 12098.21 | 12267.693 | — | 71545.621 | 18 | 13 | 14 | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 4229.596 | 8384.376 | 8515.226 | — | 13953.178 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 5097.947 | 9270.382 | 9398.723 | — | 13491.228 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 7042.682 | 7053.47 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5772.265 | 5786.964 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 4910.879 | 4934.633 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 5440.62 | 5488.431 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 4506.052 | 8512.645 | 8681.689 | — | 49924.704 | 7 | 7 | 0 | fail |
| L3-5 | ja-JP | — | 5151.678 | 8841.146 | 8988.268 | — | 32786.762 | 7 | 7 | 0 | fail |
| L3-6 | en-US | — | 1059.818 | — | — | — | 1093.082 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 995.29 | — | — | — | 1026.36 | 1 | 0 | 0 | pass |

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=244 total_ms=244 actor ttfb_ms=5735 total_ms=5736 actor_gate ttfb_ms=7175 total_ms=7176, step 2 continue A ttfb_ms=228 total_ms=229 B ttfb_ms=218 total_ms=220 actor ttfb_ms=8349 total_ms=8350 actor_gate ttfb_ms=2798 total_ms=2798, step 3 continue A ttfb_ms=319 total_ms=319 B ttfb_ms=399 total_ms=400 actor ttfb_ms=4259 total_ms=4260 actor_gate ttfb_ms=2396 total_ms=2397, step 4 continue A ttfb_ms=210 total_ms=211 B ttfb_ms=348 total_ms=349 actor ttfb_ms=3551 total_ms=3551 actor_gate ttfb_ms=6850 total_ms=6850, step 5 continue A ttfb_ms=320 total_ms=321 B ttfb_ms=502 total_ms=503 actor ttfb_ms=4482 total_ms=4482 actor_gate ttfb_ms=2946 total_ms=2946, step 6 continue A ttfb_ms=263 total_ms=264 B ttfb_ms=409 total_ms=410 actor ttfb_ms=4418 total_ms=4419 actor_gate ttfb_ms=2715 total_ms=2715, step 7 continue A ttfb_ms=232 total_ms=232 B ttfb_ms=270 total_ms=271 actor ttfb_ms=4120 total_ms=4120 actor_gate ttfb_ms=2522 total_ms=2522, step 8 continue A ttfb_ms=356 total_ms=356 B ttfb_ms=470 total_ms=471 actor_gate ttfb_ms=3211 total_ms=3211, step 9 continue A ttfb_ms=194 total_ms=195 B ttfb_ms=303 total_ms=303 actor_gate ttfb_ms=3566 total_ms=3566, step 10 confirmation_required A ttfb_ms=312 total_ms=313

- completion_unconfirmed

- confirmation_required

- unsupported_background
