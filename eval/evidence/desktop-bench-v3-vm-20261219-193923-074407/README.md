# hrns desktop text v3 · background · live · vm · 2026-12-19T10:42:31.111697+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 7e081b09ad64a98ac0583aa14ae98b49087dd3fb
Binary SHA-256 `81d1d9da6121c6382e926b1e61d5c2d127b28ae9308994105ae268d3d529bc12`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | 7880.216 | 15778.067 | 15935.039 | — | 74002.421 | 12 | 12 | 8 | fail |
| L3-2 | en-US | — | 3957.585 | 9032.846 | 9164.752 | — | 43789.686 | 5 | 5 | 0 | fail |
| L3-2 | ja-JP | — | 4757.866 | 8374.302 | 8515.265 | — | 30191.612 | 4 | 4 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 8582.359 | 8611.052 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5444.768 | 5477.629 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 6967.835 | 7000.889 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 5624.676 | 5645.399 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 4329.955 | 8225.484 | 8406.165 | — | 27087.973 | 6 | 5 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 1035.867 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 881.197 | — | — | — | 910.571 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 963.735 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=253 total_ms=254 actor ttfb_ms=5002 total_ms=5003 actor_gate ttfb_ms=3697 total_ms=3698, step 2 continue A ttfb_ms=190 total_ms=190 B ttfb_ms=183 total_ms=183 actor ttfb_ms=6815 total_ms=6815 actor_gate ttfb_ms=3696 total_ms=3696, step 3 continue A ttfb_ms=420 total_ms=421 B ttfb_ms=661 total_ms=661 actor_gate ttfb_ms=3519 total_ms=3520, step 4 continue A ttfb_ms=180 total_ms=180 B ttfb_ms=420 total_ms=420 actor_gate ttfb_ms=3391 total_ms=3392, step 5 continue A ttfb_ms=187 total_ms=187 B ttfb_ms=307 total_ms=308 actor ttfb_ms=4175 total_ms=4176 actor_gate ttfb_ms=2545 total_ms=2545, step 6 continue A ttfb_ms=342 total_ms=343 B ttfb_ms=345 total_ms=346 actor ttfb_ms=3974 total_ms=3975 actor_gate ttfb_ms=4196 total_ms=4196, step 7 continue A ttfb_ms=172 total_ms=173 B ttfb_ms=288 total_ms=289 actor ttfb_ms=2346 total_ms=2347 actor_gate ttfb_ms=2410 total_ms=2411, step 8 continue A ttfb_ms=540 total_ms=540 B ttfb_ms=294 total_ms=294 actor ttfb_ms=3333 total_ms=3333 actor_gate ttfb_ms=4465 total_ms=4466, step 9 continue A ttfb_ms=158 total_ms=158 B ttfb_ms=412 total_ms=413 actor ttfb_ms=3579 total_ms=3579 actor_gate ttfb_ms=3872 total_ms=3872, step 10 in_progress A ttfb_ms=177 total_ms=178 actor ttfb_ms=2671 total_ms=2671 actor_gate ttfb_ms=5341 total_ms=5342 pending B

- actor_timeout

- completion_unconfirmed

- confirmation_required

- unsupported_background
