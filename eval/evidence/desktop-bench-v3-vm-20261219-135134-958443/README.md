# hrns desktop text v3 · background · live · vm · 2026-12-19T04:54:36.121287+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 01f4afe3f8ed1d323c96981f6f68e4e5cecdbbaa
Binary SHA-256 `5b8ca438e53db31e7d65b5850a8c15c93f149e087c89bc327c564e48e80eb9a7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 3209.664 | 7075.093 | 7195.05 | — | 11182.166 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 3257.528 | 9452.836 | 9583.598 | — | 14221.654 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 7139.176 | 7153.278 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5932.986 | 5946.115 | 0 | 1 | 1 | fail |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | — | — | — | — | 820.235 | 1 | 0 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 636.475 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 695.106 | — | — | — | 709.373 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 797.846 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=297 total_ms=298 actor ttfb_ms=4675 total_ms=4676 actor_gate ttfb_ms=4670 total_ms=4670, step 2 continue A ttfb_ms=169 total_ms=170 B ttfb_ms=624 total_ms=624 actor ttfb_ms=4005 total_ms=4005 actor_gate ttfb_ms=3080 total_ms=3081, step 3 continue A ttfb_ms=393 total_ms=394 B ttfb_ms=284 total_ms=284 actor ttfb_ms=2762 total_ms=2762 actor_gate ttfb_ms=2655 total_ms=2656, step 4 continue A ttfb_ms=236 total_ms=237 B ttfb_ms=339 total_ms=340 actor_gate ttfb_ms=2547 total_ms=2548, step 5 continue A ttfb_ms=165 total_ms=166 B ttfb_ms=367 total_ms=368 actor ttfb_ms=4446 total_ms=4446 actor_gate ttfb_ms=2395 total_ms=2395, step 6 continue A ttfb_ms=314 total_ms=315 B ttfb_ms=473 total_ms=474 actor ttfb_ms=2443 total_ms=2443 actor_gate ttfb_ms=2755 total_ms=2755, step 7 continue A ttfb_ms=177 total_ms=178 B ttfb_ms=304 total_ms=305 actor ttfb_ms=2861 total_ms=2865 actor_gate ttfb_ms=3165 total_ms=3166, step 8 continue A ttfb_ms=160 total_ms=161 B ttfb_ms=378 total_ms=378 actor ttfb_ms=3964 total_ms=3966 actor_gate ttfb_ms=2275 total_ms=2275, step 9 continue A ttfb_ms=425 total_ms=425 B ttfb_ms=212 total_ms=213 actor ttfb_ms=3983 total_ms=3984 actor_gate ttfb_ms=2871 total_ms=2872, step 10 continue A ttfb_ms=172 total_ms=172 B ttfb_ms=184 total_ms=184 actor ttfb_ms=3044 total_ms=3045 actor_gate ttfb_ms=2884 total_ms=2885, step 11 continue A ttfb_ms=161 total_ms=162 B ttfb_ms=199 total_ms=200 actor ttfb_ms=2870 total_ms=2870 actor_gate ttfb_ms=3718 total_ms=3719, step 12 in_progress A ttfb_ms=214 total_ms=215 pending actor

- confirmation_required

- native state or operation mismatch

- unsupported_background
