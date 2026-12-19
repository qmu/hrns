# hrns desktop text v3 · background · live · vm · 2026-12-19T05:19:17.182633+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b1c332657cda93b7c927698c1a9c7d2a94cf6713
Binary SHA-256 `fbedc1286812f1333fdf4aeb86266738301b34ed56a3b6e0381cb2463e45bfe8`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 5336.53 | 10330.374 | 10459.653 | — | 68554.709 | 16 | 14 | 12 | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 3474.917 | 6992.015 | 7125.586 | — | 12312.803 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 3678.207 | 7568.743 | 7705.674 | — | 11044.651 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 5227.251 | 5240.414 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 4777.787 | 4797.756 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | — | — | — | — | 816.595 | 1 | 0 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 770.766 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 821.227 | — | — | — | 835.215 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 769.229 | — | — | — | 781.798 | 1 | 0 | 0 | pass |

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=156 total_ms=157 actor ttfb_ms=6570 total_ms=6573 actor_gate ttfb_ms=4600 total_ms=4605, step 2 continue A ttfb_ms=163 total_ms=163 B ttfb_ms=331 total_ms=333 actor ttfb_ms=3451 total_ms=3456 actor_gate ttfb_ms=3550 total_ms=3554, step 3 continue A ttfb_ms=159 total_ms=160 B ttfb_ms=445 total_ms=446 actor ttfb_ms=4482 total_ms=4483 actor_gate ttfb_ms=2815 total_ms=2818, step 4 continue A ttfb_ms=164 total_ms=165 B ttfb_ms=463 total_ms=464 actor ttfb_ms=8119 total_ms=8121 actor_gate ttfb_ms=4069 total_ms=4070, step 5 continue A ttfb_ms=161 total_ms=162 B ttfb_ms=317 total_ms=319 actor ttfb_ms=2861 total_ms=2866 actor_gate ttfb_ms=2723 total_ms=2727, step 6 continue A ttfb_ms=326 total_ms=328 B ttfb_ms=335 total_ms=337 actor ttfb_ms=3562 total_ms=3568 actor_gate ttfb_ms=3513 total_ms=3517, step 7 continue A ttfb_ms=214 total_ms=215 B ttfb_ms=1130 total_ms=1132 actor ttfb_ms=3778 total_ms=3782 actor_gate ttfb_ms=2410 total_ms=2413, step 8 continue A ttfb_ms=169 total_ms=170 B ttfb_ms=304 total_ms=305 actor ttfb_ms=3126 total_ms=3130 actor_gate ttfb_ms=2840 total_ms=2846, step 9 continue A ttfb_ms=337 total_ms=343 B ttfb_ms=229 total_ms=230 actor ttfb_ms=3323 total_ms=3324 actor_gate ttfb_ms=3128 total_ms=3132, step 10 in_progress A ttfb_ms=157 total_ms=158 actor ttfb_ms=3667 total_ms=3673 pending actor_gate

- confirmation_required

- unsupported_background
