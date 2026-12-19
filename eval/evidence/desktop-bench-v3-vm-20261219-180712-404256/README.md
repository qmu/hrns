# hrns desktop text v3 · background · live · vm · 2026-12-19T09:10:08.376747+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ce940e6055e5cca9fe77c79949861e53879ebfc2
Binary SHA-256 `2764bdd2417841918bcf095b3c7918667c64cd0f388abd87d09079a7bd2cc22d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | 7779.232 | 13948.365 | 14105.992 | — | 77438.733 | 16 | 15 | 12 | fail |
| L3-2 | en-US | — | 3729.082 | 8477.697 | 8612.676 | — | 12739.713 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4070.436 | 8632.2 | 8779.306 | — | 12319.12 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 4754.21 | 4770.589 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5470.992 | 5483.336 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 6467.982 | 6505.482 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 5198.141 | 5219.694 | 0 | 1 | 1 | fail |
| L3-5 | en-US | — | 3495.031 | 8077.496 | 8216.177 | — | 30894.459 | 7 | 6 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 699.092 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 758.94 | — | — | — | 781.997 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 815.344 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=336 total_ms=337 actor ttfb_ms=8989 total_ms=8990 actor_gate ttfb_ms=6770 total_ms=6771, step 2 continue A ttfb_ms=212 total_ms=213 B ttfb_ms=417 total_ms=419 actor ttfb_ms=6570 total_ms=6571 actor_gate ttfb_ms=4222 total_ms=4223, step 3 continue A ttfb_ms=286 total_ms=286 B ttfb_ms=555 total_ms=556 actor_gate ttfb_ms=4198 total_ms=4198, step 4 continue A ttfb_ms=195 total_ms=196 B ttfb_ms=349 total_ms=349 actor_gate ttfb_ms=3382 total_ms=3383, step 5 continue A ttfb_ms=199 total_ms=199 B ttfb_ms=365 total_ms=366 actor ttfb_ms=3384 total_ms=3385 actor_gate ttfb_ms=3242 total_ms=3243, step 6 continue A ttfb_ms=223 total_ms=224 B ttfb_ms=587 total_ms=587 actor ttfb_ms=4544 total_ms=4545 actor_gate ttfb_ms=4673 total_ms=4673, step 7 continue A ttfb_ms=179 total_ms=180 B ttfb_ms=308 total_ms=309 actor ttfb_ms=3284 total_ms=3285 actor_gate ttfb_ms=2702 total_ms=2702, step 8 continue A ttfb_ms=296 total_ms=296 B ttfb_ms=337 total_ms=338 actor ttfb_ms=3654 total_ms=3654 actor_gate ttfb_ms=2790 total_ms=2791, step 9 continue A ttfb_ms=402 total_ms=402 B ttfb_ms=274 total_ms=274 actor ttfb_ms=3110 total_ms=3111 actor_gate ttfb_ms=3772 total_ms=3772

- confirmation_required

- native state or operation mismatch

- unsupported_background
