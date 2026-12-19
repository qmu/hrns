# hrns desktop text v3 · background · live · vm · 2026-12-19T09:54:19.750002+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b9889ae1b74b947ff7d54a25c69ce546c930cc27
Binary SHA-256 `095fa636a3043664991664106129f2230682e4251abb0d4988d6343b00409aa0`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | 8270.567 | 12282.709 | 12422.023 | — | 28609.321 | 2 | 3 | 0 | fail |
| L3-2 | en-US | — | 4303.845 | 8041.562 | 8189.714 | — | 12482.889 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4357.146 | 9736.914 | 9872.258 | — | 14649.435 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 9358.017 | 9379.419 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5323.157 | 5335.906 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 6160.894 | 6174.423 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 4910.483 | 4932.671 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 3631.257 | 8543.443 | 8705.558 | — | 26291.468 | 6 | 5 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 595.448 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 787.936 | — | — | — | 800.892 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 809.122 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=293 total_ms=294 actor ttfb_ms=4038 total_ms=4039 actor_gate ttfb_ms=3990 total_ms=3990, step 2 continue A ttfb_ms=168 total_ms=168 B ttfb_ms=184 total_ms=184 actor ttfb_ms=3660 total_ms=3660 actor_gate ttfb_ms=3090 total_ms=3090, step 3 continue A ttfb_ms=161 total_ms=162 B ttfb_ms=431 total_ms=431 actor_gate ttfb_ms=6630 total_ms=6630, step 4 continue A ttfb_ms=159 total_ms=159 B ttfb_ms=326 total_ms=327 actor_gate ttfb_ms=3196 total_ms=3197, step 5 continue A ttfb_ms=165 total_ms=166 B ttfb_ms=348 total_ms=348 actor ttfb_ms=2995 total_ms=2996 actor_gate ttfb_ms=3098 total_ms=3100, step 6 continue A ttfb_ms=322 total_ms=323 B ttfb_ms=468 total_ms=469 actor ttfb_ms=3348 total_ms=3352 actor_gate ttfb_ms=3010 total_ms=3015, step 7 continue A ttfb_ms=243 total_ms=244 B ttfb_ms=369 total_ms=370 actor ttfb_ms=4148 total_ms=4152 actor_gate ttfb_ms=3070 total_ms=3073, step 8 continue A ttfb_ms=416 total_ms=417 B ttfb_ms=342 total_ms=342 actor ttfb_ms=3990 total_ms=3991 actor_gate ttfb_ms=3513 total_ms=3514, step 9 continue A ttfb_ms=167 total_ms=168 B ttfb_ms=236 total_ms=237 actor ttfb_ms=4017 total_ms=4018 actor_gate ttfb_ms=3822 total_ms=3824, step 10 continue A ttfb_ms=328 total_ms=331 B ttfb_ms=180 total_ms=181 actor ttfb_ms=2861 total_ms=2865 actor_gate ttfb_ms=3487 total_ms=3491, step 11 in_progress A ttfb_ms=158 total_ms=159 actor ttfb_ms=3049 total_ms=3051 pending actor_gate

- actor_timeout

- confirmation_required
