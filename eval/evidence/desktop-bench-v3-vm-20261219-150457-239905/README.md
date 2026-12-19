# hrns desktop text v3 · background · live · vm · 2026-12-19T06:07:44.280256+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c9dd04279c9f6450cec362e3efbd70dcc61202e4
Binary SHA-256 `7950acfd5b9b512e7ba4513bdcfc9b71551dfc494adaba341d73fec5862e3471`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | — | — | — | — | 3608.72 | 1 | 1 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 5316.131 | 1 | 1 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 4833.303 | 4852.058 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6754.008 | 6765.723 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | — | — | — | — | 713.922 | 1 | 0 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 616.188 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 668.889 | — | — | — | 682.984 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 862.922 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=627 total_ms=627 actor ttfb_ms=7549 total_ms=7549 actor_gate ttfb_ms=5568 total_ms=5569, step 2 continue A ttfb_ms=402 total_ms=402 B ttfb_ms=206 total_ms=207 actor ttfb_ms=6700 total_ms=6701 actor_gate ttfb_ms=3093 total_ms=3094, step 3 continue A ttfb_ms=323 total_ms=324 B ttfb_ms=346 total_ms=346 actor ttfb_ms=5472 total_ms=5473 actor_gate ttfb_ms=2743 total_ms=2744, step 4 continue A ttfb_ms=383 total_ms=384 B ttfb_ms=314 total_ms=315 actor_gate ttfb_ms=2768 total_ms=2769, step 5 continue A ttfb_ms=216 total_ms=216 B ttfb_ms=444 total_ms=444 actor ttfb_ms=3377 total_ms=3377 actor_gate ttfb_ms=3097 total_ms=3100, step 6 continue A ttfb_ms=171 total_ms=172 B ttfb_ms=709 total_ms=711 actor ttfb_ms=3111 total_ms=3112 actor_gate ttfb_ms=4927 total_ms=4928, step 7 continue A ttfb_ms=395 total_ms=398 B ttfb_ms=273 total_ms=273 actor ttfb_ms=3180 total_ms=3184 actor_gate ttfb_ms=2785 total_ms=2787, step 8 continue A ttfb_ms=392 total_ms=396 B ttfb_ms=340 total_ms=341 actor ttfb_ms=4242 total_ms=4248 actor_gate ttfb_ms=3734 total_ms=3737, step 9 continue A ttfb_ms=335 total_ms=336 B ttfb_ms=200 total_ms=201 actor ttfb_ms=3967 total_ms=3968 actor_gate ttfb_ms=2870 total_ms=2874, step 10 in_progress A ttfb_ms=173 total_ms=174 pending actor

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=332 total_ms=333 actor ttfb_ms=9150 total_ms=9154 actor_gate ttfb_ms=5148 total_ms=5154, step 2 continue A ttfb_ms=591 total_ms=598 B ttfb_ms=213 total_ms=214 actor ttfb_ms=6641 total_ms=6647 actor_gate ttfb_ms=5538 total_ms=5542, step 3 continue A ttfb_ms=178 total_ms=179 B ttfb_ms=776 total_ms=776 actor ttfb_ms=4634 total_ms=4639 actor_gate ttfb_ms=2494 total_ms=2498, step 4 continue A ttfb_ms=393 total_ms=394 B ttfb_ms=395 total_ms=396 actor ttfb_ms=3282 total_ms=3283 actor_gate ttfb_ms=3154 total_ms=3158, step 5 continue A ttfb_ms=568 total_ms=572 B ttfb_ms=643 total_ms=649 actor ttfb_ms=4044 total_ms=4051 actor_gate ttfb_ms=3208 total_ms=3213, step 6 continue A ttfb_ms=209 total_ms=210 B ttfb_ms=329 total_ms=330 actor ttfb_ms=3390 total_ms=3394 actor_gate ttfb_ms=2539 total_ms=2545, step 7 continue A ttfb_ms=169 total_ms=171 B ttfb_ms=293 total_ms=294 actor ttfb_ms=3663 total_ms=3665 actor_gate ttfb_ms=3109 total_ms=3110, step 8 continue A ttfb_ms=160 total_ms=161 B ttfb_ms=500 total_ms=501 actor ttfb_ms=4615 total_ms=4620 actor_gate ttfb_ms=3233 total_ms=3236, step 9 in_progress A ttfb_ms=312 total_ms=314 actor ttfb_ms=4045 total_ms=4053 pending actor_gate

- confirmation_required

- unsupported_background
