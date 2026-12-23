# hrns desktop text v4 · background + drive · live · vm · 2026-12-23T15:31:35.692991+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=988 total_ms=2596, step 2 continue A ttfb_ms=916 total_ms=5505, step 3 continue A ttfb_ms=1063 total_ms=4666 A_reask ttfb_ms=1068 total_ms=3624, step 4 continue A ttfb_ms=844 total_ms=8483, step 5 continue A ttfb_ms=899 total_ms=11063, step 6 continue A ttfb_ms=891 total_ms=6679, step 7 continue A ttfb_ms=579 total_ms=17753, step 8 continue A ttfb_ms=510 total_ms=17627 A_reask ttfb_ms=805 total_ms=997, step 9 in_progress pending A) | — | False |
| L7-1 (background) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1454 total_ms=4339, step 2 continue A ttfb_ms=1275 total_ms=9524 A_reask ttfb_ms=1464 total_ms=3226, step 3 continue A ttfb_ms=675 total_ms=5384, step 4 continue A ttfb_ms=577 total_ms=6019, step 5 continue A ttfb_ms=916 total_ms=5510, step 6 continue A ttfb_ms=867 total_ms=12519, step 7 continue A ttfb_ms=531 total_ms=11339, step 8 continue A ttfb_ms=466 total_ms=13039, step 9 continue, step 10 continue, step 11 continue, step 12 continue, step 13 continue A ttfb_ms=668 total_ms=6195, step 14 in_progress pending A) | — | False |
| L7-2 (background) | en-US | — | 2777.714 | — | — | — | 25763.34 | 6 | 2 | 2 | fail (target_denied) | False | False |
| L7-2 (background) | ja-JP | — | 5560.777 | 25213.921 | 25365.46 | — | 69650.377 | 11 | 4 | 5 | fail (target_denied) | False | False |
| L7-3 (background) | en-US | — | 2909.368 | 3319.619 | 9235.488 | — | 9718.606 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 1567.359 | 1975.622 | 6418.621 | — | 6692.216 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=670 total_ms=1586, step 2 continue A ttfb_ms=1224 total_ms=4200 C1 ttfb_ms=3441 total_ms=3446, step 3 continue A ttfb_ms=1340 total_ms=19848 A_reask ttfb_ms=1103 total_ms=1335, step 4 continue A ttfb_ms=612 total_ms=19119 A_reask ttfb_ms=1016 total_ms=1408 B ttfb_ms=15709 total_ms=15709, step 5 continue A ttfb_ms=1483 total_ms=7048, step 6 cancelled A ttfb_ms=1631 total_ms=3267 A_reask ttfb_ms=1301 total_ms=3815) | — | False |
| L7-4 (drive) | ja-JP | — | — | — | — | — | — | — | — | — | fail (TimeoutError during text or fixture wait (L7-4 ja-JP) step 1 continue A ttfb_ms=1415 total_ms=19532 A_reask ttfb_ms=1086 total_ms=1366 B ttfb_ms=11505 total_ms=11509, step 2 continue A ttfb_ms=1331 total_ms=3421 C1 ttfb_ms=3370 total_ms=3371, step 3 continue A ttfb_ms=937 total_ms=20105 A_reask ttfb_ms=1009 total_ms=1248, step 4 continue A ttfb_ms=1440 total_ms=3927, step 5 cancelled A ttfb_ms=1254 total_ms=20717) | — | False |
| L7-5 (drive) | en-US | — | 6390.7 | 6664.305 | 6816.831 | — | 56033.174 | 8 | 0 | 7 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 15321.081 | 15611.588 | 15755.536 | — | 64372.477 | 9 | 0 | 8 | pass | True | False |

State success 4/6 measured. Verifier rejected 0/4 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | — | — | — | — | — | — | — | — |
| L7-1 | ja-JP | — | — | — | — | — | — | — | — |
| L7-2 | en-US | — | — | 6887.906 | 14683.179 | 25763.34 | 15762.253 | — | — |
| L7-2 | ja-JP | 15314.776 | 25938.2 | 8918.12 | 21233.681 | 69650.377 | 59599.693 | — | — |
| L7-3 | en-US | 9235.488 | 9698.95 | 9418.461 | 9418.461 | 9718.606 | — | 124.881 | — |
| L7-3 | ja-JP | 6418.621 | 6645.919 | 6238.538 | 6238.538 | 6692.216 | — | 311.215 | — |
| L7-4 | en-US | — | — | — | — | — | — | — | — |
| L7-4 | ja-JP | — | — | — | — | — | — | — | — |
| L7-5 | en-US | 6816.831 | 7480.718 | 7143.795 | 13420.667 | 56033.174 | — | — | 166.224 |
| L7-5 | ja-JP | 15755.536 | 16462.728 | 8038.894 | 18668.08 | 64372.477 | — | — | 174.473 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L7-1 en-US) step 1 continue A ttfb_ms=988 total_ms=2596, step 2 continue A ttfb_ms=916 total_ms=5505, step 3 continue A ttfb_ms=1063 total_ms=4666 A_reask ttfb_ms=1068 total_ms=3624, step 4 continue A ttfb_ms=844 total_ms=8483, step 5 continue A ttfb_ms=899 total_ms=11063, step 6 continue A ttfb_ms=891 total_ms=6679, step 7 continue A ttfb_ms=579 total_ms=17753, step 8 continue A ttfb_ms=510 total_ms=17627 A_reask ttfb_ms=805 total_ms=997, step 9 in_progress pending A

- TimeoutError during text or fixture wait (L7-1 ja-JP) step 1 continue A ttfb_ms=1454 total_ms=4339, step 2 continue A ttfb_ms=1275 total_ms=9524 A_reask ttfb_ms=1464 total_ms=3226, step 3 continue A ttfb_ms=675 total_ms=5384, step 4 continue A ttfb_ms=577 total_ms=6019, step 5 continue A ttfb_ms=916 total_ms=5510, step 6 continue A ttfb_ms=867 total_ms=12519, step 7 continue A ttfb_ms=531 total_ms=11339, step 8 continue A ttfb_ms=466 total_ms=13039, step 9 continue, step 10 continue, step 11 continue, step 12 continue, step 13 continue A ttfb_ms=668 total_ms=6195, step 14 in_progress pending A

- TimeoutError during text or fixture wait (L7-4 en-US) step 1 continue A ttfb_ms=670 total_ms=1586, step 2 continue A ttfb_ms=1224 total_ms=4200 C1 ttfb_ms=3441 total_ms=3446, step 3 continue A ttfb_ms=1340 total_ms=19848 A_reask ttfb_ms=1103 total_ms=1335, step 4 continue A ttfb_ms=612 total_ms=19119 A_reask ttfb_ms=1016 total_ms=1408 B ttfb_ms=15709 total_ms=15709, step 5 continue A ttfb_ms=1483 total_ms=7048, step 6 cancelled A ttfb_ms=1631 total_ms=3267 A_reask ttfb_ms=1301 total_ms=3815

- TimeoutError during text or fixture wait (L7-4 ja-JP) step 1 continue A ttfb_ms=1415 total_ms=19532 A_reask ttfb_ms=1086 total_ms=1366 B ttfb_ms=11505 total_ms=11509, step 2 continue A ttfb_ms=1331 total_ms=3421 C1 ttfb_ms=3370 total_ms=3371, step 3 continue A ttfb_ms=937 total_ms=20105 A_reask ttfb_ms=1009 total_ms=1248, step 4 continue A ttfb_ms=1440 total_ms=3927, step 5 cancelled A ttfb_ms=1254 total_ms=20717

- target_denied
