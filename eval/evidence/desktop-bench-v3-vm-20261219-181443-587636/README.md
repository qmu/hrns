# hrns desktop text v3 · background · live · vm · 2026-12-19T09:17:29.399125+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ce940e6055e5cca9fe77c79949861e53879ebfc2
Binary SHA-256 `2764bdd2417841918bcf095b3c7918667c64cd0f388abd87d09079a7bd2cc22d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 6297.783 | 10029.778 | 10166.557 | — | 76254.828 | 18 | 14 | 14 | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 3794.137 | 7545.082 | 7693.669 | — | 11909.199 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4217.538 | 11067.18 | 11208.405 | — | 17328.043 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 7732.135 | 7794.359 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6323.782 | 6361.381 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 6054.072 | 6090.697 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 5975.842 | 6013.144 | 0 | 1 | 1 | fail |
| L3-5 | en-US | — | 5523.603 | 9585.511 | 9741.661 | — | 40894.535 | 7 | 7 | 0 | fail |
| L3-5 | ja-JP | — | 5401.878 | 9881.763 | 10046.983 | — | 35857.27 | 4 | 5 | 0 | fail |
| L3-6 | en-US | — | 753.232 | — | — | — | 767.495 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 1012.621 | — | — | — | 1042.339 | 1 | 0 | 0 | pass |

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=246 total_ms=246 actor ttfb_ms=4878 total_ms=4879 actor_gate ttfb_ms=6531 total_ms=6535, step 2 continue A ttfb_ms=201 total_ms=202 B ttfb_ms=232 total_ms=232 actor ttfb_ms=4769 total_ms=4770 actor_gate ttfb_ms=2797 total_ms=2800, step 3 continue A ttfb_ms=212 total_ms=213 B ttfb_ms=388 total_ms=388 actor ttfb_ms=3873 total_ms=3874 actor_gate ttfb_ms=8626 total_ms=8630, step 4 continue A ttfb_ms=279 total_ms=282 B ttfb_ms=564 total_ms=565 actor ttfb_ms=3401 total_ms=3405 actor_gate ttfb_ms=2823 total_ms=2826, step 5 continue A ttfb_ms=348 total_ms=351 B ttfb_ms=291 total_ms=292 actor ttfb_ms=4592 total_ms=4596 actor_gate ttfb_ms=3618 total_ms=3623, step 6 continue A ttfb_ms=220 total_ms=221 B ttfb_ms=298 total_ms=299 actor ttfb_ms=4606 total_ms=4610 actor_gate ttfb_ms=3529 total_ms=3533, step 7 continue A ttfb_ms=348 total_ms=349 B ttfb_ms=305 total_ms=305 actor ttfb_ms=4677 total_ms=4678 actor_gate ttfb_ms=3942 total_ms=3942, step 8 continue A ttfb_ms=230 total_ms=234 B ttfb_ms=275 total_ms=276 actor_gate ttfb_ms=3874 total_ms=3879, step 9 continue A ttfb_ms=224 total_ms=225 B ttfb_ms=387 total_ms=388 actor_gate ttfb_ms=3335 total_ms=3335, step 10 in_progress A ttfb_ms=199 total_ms=200 pending actor

- coexistence_violation

- completion_unconfirmed

- confirmation_required

- native state or operation mismatch
