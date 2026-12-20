# hrns desktop text v3 · background + drive · offline · vm · 2026-12-20T04:51:35.122561+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d098eeff92415228facad62244685c54a1a0f24f
Binary SHA-256 `debd063321790e3ababa0204fd40e6af868455fcf2426c2a26867404f9bae53e`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1383.36 | 1391.1 | 2100.209 | — | 9991.837 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1815.806 | 1817.906 | 1957.841 | — | 10077.823 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 532.442 | 544.576 | 687.548 | 10297.603 | 10309.307 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 470.436 | 494.54 | 638.509 | 10202.975 | 10213.276 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9445.573 | 9457.982 | 9680.042 | — | 10461.146 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6119.825 | 6128.562 | 6352.61 | — | 6853.53 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 516.815 | 566.183 | 793.257 | — | 1661.242 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 525.47 | 572.421 | 813.909 | — | 1699.043 | 1 | 0 | 1 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 537.468 | 565.692 | 718.49 | — | 5278.383 | 12 | 0 | 13 | pass |
| L7-5 (drive) | ja-JP | — | 542.353 | 577.015 | 721.478 | — | 5256.283 | 12 | 0 | 12 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2100.209 | 2704.441 | 881.952 | 1009.865 | 9991.837 | — | — | — |
| L7-1 | ja-JP | 1957.841 | 2619.414 | 847.561 | 1087.937 | 10077.823 | — | — | — |
| L7-2 | en-US | -9346.467 | -8632.518 | 1053.675 | 1127.798 | 10309.307 | 275.292 | — | — |
| L7-2 | ja-JP | -9402.528 | -8838.504 | 950.368 | 1128.818 | 10213.276 | 172.239 | — | — |
| L7-3 | en-US | 9680.042 | 10450.864 | 1096.036 | 1168.562 | 10461.146 | — | 571.569 | — |
| L7-3 | ja-JP | 6352.61 | 6841.627 | 1109.152 | 1176.394 | 6853.53 | — | 244.748 | — |
| L7-4 | en-US | 793.257 | — | 1361.105 | 1361.105 | 1661.242 | — | — | — |
| L7-4 | ja-JP | 813.909 | — | 1367.007 | 1367.007 | 1699.043 | — | — | — |
| L7-5 | en-US | 718.49 | 1445.97 | 775.873 | 1107.584 | 5278.383 | — | — | 54.86 |
| L7-5 | ja-JP | 721.478 | 1413.46 | 786.139 | 1080.91 | 5256.283 | — | — | 54.632 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
