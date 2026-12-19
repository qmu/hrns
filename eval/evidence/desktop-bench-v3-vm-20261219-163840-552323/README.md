# hrns desktop text v3 · background · live · vm · 2026-12-19T07:41:59.898708+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0b07f81e533ab7a1b27006d434988482fb1da36b
Binary SHA-256 `c05504df5ff7229aa90199fd4d52d94ba93cdcb48fb0e30d054eba7d192b73ff`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | — | — | — | — | 5536.693 | 1 | 1 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 4518.758 | 1 | 1 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 7235.354 | 7268.043 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6338.167 | 6369.83 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 11961.089 | 12004.788 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 5840.472 | 5869.58 | 0 | 1 | 1 | fail |
| L3-5 | en-US | — | — | — | — | — | 1065.663 | 1 | 0 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 977.758 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 674.137 | — | — | — | 692.356 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 757.582 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=302 total_ms=302 actor ttfb_ms=6287 total_ms=6287 actor_gate ttfb_ms=5281 total_ms=5281, step 2 continue A ttfb_ms=299 total_ms=300 B ttfb_ms=202 total_ms=202 actor ttfb_ms=9117 total_ms=9119 actor_gate ttfb_ms=2685 total_ms=2686, step 3 continue A ttfb_ms=180 total_ms=185 B ttfb_ms=497 total_ms=497 actor_gate ttfb_ms=3356 total_ms=3357, step 4 continue A ttfb_ms=168 total_ms=168 B ttfb_ms=394 total_ms=395 actor_gate ttfb_ms=2512 total_ms=2512, step 5 continue A ttfb_ms=247 total_ms=248 B ttfb_ms=776 total_ms=777 actor ttfb_ms=3955 total_ms=3955 actor_gate ttfb_ms=3204 total_ms=3204, step 6 continue A ttfb_ms=215 total_ms=216 B ttfb_ms=287 total_ms=288 actor ttfb_ms=3667 total_ms=3667 actor_gate ttfb_ms=2938 total_ms=2939, step 7 continue A ttfb_ms=169 total_ms=170 B ttfb_ms=404 total_ms=404 actor ttfb_ms=2770 total_ms=2771 actor_gate ttfb_ms=3290 total_ms=3290, step 8 continue A ttfb_ms=166 total_ms=166 B ttfb_ms=280 total_ms=281 actor ttfb_ms=2902 total_ms=2903 actor_gate ttfb_ms=3677 total_ms=3678, step 9 continue A ttfb_ms=156 total_ms=156 B ttfb_ms=211 total_ms=211 actor ttfb_ms=3197 total_ms=3197 actor_gate ttfb_ms=3820 total_ms=3820, step 10 continue A ttfb_ms=209 total_ms=210 B ttfb_ms=189 total_ms=190 actor ttfb_ms=3706 total_ms=3707 actor_gate ttfb_ms=3539 total_ms=3540, step 11 in_progress pending A

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=422 total_ms=422 actor ttfb_ms=9201 total_ms=9202 actor_gate ttfb_ms=5661 total_ms=5663, step 2 continue A ttfb_ms=182 total_ms=183 B ttfb_ms=225 total_ms=226 actor ttfb_ms=5672 total_ms=5672 actor_gate ttfb_ms=2655 total_ms=2656, step 3 continue A ttfb_ms=346 total_ms=347 B ttfb_ms=413 total_ms=413 actor ttfb_ms=3846 total_ms=3847 actor_gate ttfb_ms=3858 total_ms=3859, step 4 continue A ttfb_ms=222 total_ms=222 B ttfb_ms=483 total_ms=483 actor ttfb_ms=4191 total_ms=4192 actor_gate ttfb_ms=3480 total_ms=3480, step 5 continue A ttfb_ms=321 total_ms=322 B ttfb_ms=462 total_ms=462 actor ttfb_ms=4187 total_ms=4188 actor_gate ttfb_ms=3470 total_ms=3471, step 6 continue A ttfb_ms=165 total_ms=165 B ttfb_ms=338 total_ms=338 actor ttfb_ms=3801 total_ms=3802 actor_gate ttfb_ms=3695 total_ms=3696, step 7 continue A ttfb_ms=176 total_ms=177 B ttfb_ms=515 total_ms=515 actor ttfb_ms=3645 total_ms=3645 actor_gate ttfb_ms=3288 total_ms=3288, step 8 continue A ttfb_ms=175 total_ms=175 B ttfb_ms=343 total_ms=344 actor ttfb_ms=4284 total_ms=4284 actor_gate ttfb_ms=2989 total_ms=2989, step 9 in_progress A ttfb_ms=463 total_ms=464 actor ttfb_ms=3732 total_ms=3733 pending actor_gate

- confirmation_required

- native state or operation mismatch

- unsupported_background
