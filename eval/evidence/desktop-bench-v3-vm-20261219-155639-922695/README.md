# hrns desktop text v3 · background · live · vm · 2026-12-19T06:59:24.080899+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c80e147a8526b7b01397784a77c4ee80c95d5f13
Binary SHA-256 `172e2235a5d4a8bcb18d582ebf6090ce5a5c55e05b0337dde8d115f86d9878fe`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | — | — | — | — | 4537.81 | 1 | 1 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 3609.918 | 1 | 1 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 5935.376 | 5950.054 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5451.679 | 5473.815 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 4921.424 | 4940.823 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 6063.479 | 6077.652 | 0 | 1 | 1 | fail |
| L3-5 | en-US | — | — | — | — | — | 691.011 | 1 | 0 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 633.01 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 703.716 | — | — | — | 717.265 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 875.056 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=275 total_ms=276 actor ttfb_ms=7227 total_ms=7228 actor_gate ttfb_ms=5973 total_ms=5973, step 2 continue A ttfb_ms=299 total_ms=300 B ttfb_ms=300 total_ms=301 actor ttfb_ms=3950 total_ms=3950 actor_gate ttfb_ms=3638 total_ms=3638, step 3 continue A ttfb_ms=177 total_ms=178 B ttfb_ms=668 total_ms=668 actor_gate ttfb_ms=3251 total_ms=3252, step 4 continue A ttfb_ms=422 total_ms=423 B ttfb_ms=471 total_ms=472 actor_gate ttfb_ms=2562 total_ms=2562, step 5 continue A ttfb_ms=381 total_ms=381 B ttfb_ms=805 total_ms=811 actor ttfb_ms=2618 total_ms=2619 actor_gate ttfb_ms=2905 total_ms=2905, step 6 continue A ttfb_ms=187 total_ms=188 B ttfb_ms=997 total_ms=997 actor ttfb_ms=4435 total_ms=4436 actor_gate ttfb_ms=3008 total_ms=3008, step 7 continue A ttfb_ms=298 total_ms=299 B ttfb_ms=564 total_ms=565 actor ttfb_ms=2479 total_ms=2479 actor_gate ttfb_ms=2708 total_ms=2708, step 8 continue A ttfb_ms=236 total_ms=237 B ttfb_ms=326 total_ms=327 actor ttfb_ms=3501 total_ms=3502 actor_gate ttfb_ms=4601 total_ms=4601, step 9 continue A ttfb_ms=172 total_ms=173 B ttfb_ms=333 total_ms=333 actor ttfb_ms=3016 total_ms=3016 actor_gate ttfb_ms=3544 total_ms=3544, step 10 continue A ttfb_ms=228 total_ms=229 B ttfb_ms=179 total_ms=180 actor ttfb_ms=2764 total_ms=2765 actor_gate ttfb_ms=3511 total_ms=3516, step 11 in_progress A ttfb_ms=204 total_ms=204 pending actor

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=160 total_ms=160 actor ttfb_ms=3902 total_ms=3903 actor_gate ttfb_ms=6107 total_ms=6107, step 2 continue A ttfb_ms=160 total_ms=160 B ttfb_ms=183 total_ms=183 actor ttfb_ms=9275 total_ms=9276 actor_gate ttfb_ms=3028 total_ms=3029, step 3 continue A ttfb_ms=162 total_ms=163 B ttfb_ms=291 total_ms=292 actor ttfb_ms=4785 total_ms=4785 actor_gate ttfb_ms=2235 total_ms=2236, step 4 continue A ttfb_ms=160 total_ms=161 B ttfb_ms=336 total_ms=336 actor ttfb_ms=4487 total_ms=4488 actor_gate ttfb_ms=3127 total_ms=3128, step 5 continue A ttfb_ms=336 total_ms=336 B ttfb_ms=601 total_ms=601 actor ttfb_ms=4736 total_ms=4737 actor_gate ttfb_ms=2798 total_ms=2799, step 6 continue A ttfb_ms=285 total_ms=286 B ttfb_ms=339 total_ms=340 actor ttfb_ms=3492 total_ms=3492 actor_gate ttfb_ms=2624 total_ms=2624, step 7 continue A ttfb_ms=222 total_ms=223 B ttfb_ms=510 total_ms=510 actor ttfb_ms=4227 total_ms=4228 actor_gate ttfb_ms=3180 total_ms=3181, step 8 continue A ttfb_ms=321 total_ms=321 B ttfb_ms=338 total_ms=339 actor ttfb_ms=4181 total_ms=4182 actor_gate ttfb_ms=3092 total_ms=3092, step 9 continue A ttfb_ms=213 total_ms=213 B ttfb_ms=200 total_ms=200 actor ttfb_ms=3918 total_ms=3919 actor_gate ttfb_ms=3187 total_ms=3187, step 10 in_progress A ttfb_ms=385 total_ms=385 pending actor

- confirmation_required

- native state or operation mismatch

- unsupported_background
