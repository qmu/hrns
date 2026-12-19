# hrns desktop text v3 · background · live · vm · 2026-12-19T07:49:28.214974+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 0b07f81e533ab7a1b27006d434988482fb1da36b
Binary SHA-256 `c05504df5ff7229aa90199fd4d52d94ba93cdcb48fb0e30d054eba7d192b73ff`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 12903.498 | 21042.324 | 21185.759 | — | 66349.155 | 12 | 11 | 9 | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | — | — | — | — | 4830.769 | 1 | 1 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 3330.167 | 1 | 1 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 5574.875 | 5618.07 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6453.613 | 6512.701 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | 7912.561 | 0 | 1 | 0 | fail |
| L3-4 | ja-JP | — | — | — | — | 6103.255 | 6143.227 | 0 | 1 | 1 | fail |
| L3-5 | en-US | — | 6137.649 | 10954.909 | 11154.683 | — | 39533.818 | 7 | 7 | 0 | fail |
| L3-5 | ja-JP | — | 5476.254 | 10196.442 | 10375.308 | — | 41884.29 | 7 | 7 | 0 | fail |
| L3-6 | en-US | — | 3292.463 | — | — | — | 3667.917 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 5096.744 | — | — | — | 5390.318 | 1 | 0 | 0 | pass |

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=208 total_ms=209 actor ttfb_ms=5888 total_ms=5888 actor_gate ttfb_ms=6048 total_ms=6049, step 2 continue A ttfb_ms=223 total_ms=223 B ttfb_ms=218 total_ms=220 actor ttfb_ms=4802 total_ms=4803 actor_gate ttfb_ms=3646 total_ms=3646, step 3 continue A ttfb_ms=205 total_ms=208 B ttfb_ms=308 total_ms=309 actor ttfb_ms=6102 total_ms=6103 actor_gate ttfb_ms=3252 total_ms=3252, step 4 continue A ttfb_ms=224 total_ms=225 B ttfb_ms=457 total_ms=458 actor ttfb_ms=4525 total_ms=4526 actor_gate ttfb_ms=2777 total_ms=2778, step 5 continue A ttfb_ms=204 total_ms=205 B ttfb_ms=411 total_ms=412 actor ttfb_ms=3290 total_ms=3290 actor_gate ttfb_ms=3100 total_ms=3101, step 6 continue A ttfb_ms=271 total_ms=272 B ttfb_ms=615 total_ms=615 actor ttfb_ms=3023 total_ms=3024 actor_gate ttfb_ms=2938 total_ms=2938, step 7 continue A ttfb_ms=284 total_ms=284 B ttfb_ms=595 total_ms=596 actor ttfb_ms=3663 total_ms=3664 actor_gate ttfb_ms=3497 total_ms=3498, step 8 continue A ttfb_ms=262 total_ms=263 B ttfb_ms=542 total_ms=543 actor_gate ttfb_ms=2869 total_ms=2869, step 9 continue A ttfb_ms=284 total_ms=284 B ttfb_ms=574 total_ms=575 actor_gate ttfb_ms=3540 total_ms=3541, step 10 in_progress A ttfb_ms=327 total_ms=328 pending actor

- actor_stopped

- completion_unconfirmed

- native state or operation mismatch

- unsupported_background
