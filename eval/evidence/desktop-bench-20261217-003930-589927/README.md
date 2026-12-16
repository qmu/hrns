# hrns desktop voice · offline · 2026-12-17T00:39:30.589927+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · dd74f0014b2aed2faa7d32bf67cde113980da895 (working tree build)
Binary SHA-256 `5f6c8d3ad771773a66d0cf5962a7f2d8ce05c39c04cbd1a1ddd293d16b7591f0`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 204.229 | 734.089 | 1337.159 | — | — | 1471.748 | 2 | 1 | 1 | fail |
| search | ja-JP | 323.305 | 855.493 | 1458.487 | — | — | 1592.256 | 2 | 1 | 1 | fail |
| answer | en-US | 196.686 | — | — | — | 715.708 | 724.491 | 0 | 1 | 1 | pass |
| answer | ja-JP | 234.994 | — | — | — | 812.287 | 822.084 | 0 | 1 | 1 | pass |
| scroll | en-US | 166.168 | 750.143 | 1373.509 | — | — | 1490.961 | 0 | 0 | 0 | fail |
| scroll | ja-JP | 230.409 | 786.968 | 1058.121 | — | — | 1192.824 | 0 | 0 | 0 | fail |
| find | en-US | 184.227 | 665.521 | 938.161 | 1088.762 | — | 1706.57 | 0 | 0 | 0 | pass |
| find | ja-JP | 246.56 | 804.729 | 1072.586 | 1221.901 | — | 1845.857 | 0 | 0 | 0 | pass |
| click | en-US | 229.866 | 814.473 | 1334.38 | — | — | 1470.893 | 2 | 1 | 1 | fail |
| click | ja-JP | 225.639 | 792.132 | 1309.994 | — | — | 1442.918 | 2 | 1 | 1 | fail |
| exact-label click | en-US | 179.14 | 691.386 | 1211.004 | — | — | 1341.235 | 0 | 0 | 0 | fail |
| exact-label click | ja-JP | 299.39 | 777.947 | 1294.505 | — | — | 1427.949 | 0 | 0 | 0 | fail |

- overlay_unavailable

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | 715.708 / 812.287 | 2120 | Freefall stub · speech end to answer |
| scroll | — / — | 878 | Freefall stub · speech end to action |
| scroll | — / — | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1088.762 / 1221.901 | 2088 | Freefall stub · speech end to action |
| click | — / — | 2454 | Freefall stub · speech end to action |
| exact-label click | — / — | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
