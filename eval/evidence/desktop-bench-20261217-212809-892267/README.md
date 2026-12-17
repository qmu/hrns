# hrns desktop voice v2 · background · offline · 2026-12-17T21:28:09.892267+09:00

Background trials require an inactive fixture and AX-only dispatch. Find and scroll grade the visible field and list position. Drive retains the raw key checks. Keep versions and modes separate.

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 7e7e8ed5385e2dacfd2c441eded60a4dffd953d7 (working tree build)
Binary SHA-256 `766ffbec3bb66c6aba221c187c89fc531119f1bbf72026e527be7d57d1e71fdf`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 195.879 | 745.838 | 1518.12 | 1633.055 | — | 3437.421 | 2 | 0 | 2 | pass |
| search | ja-JP | 280.699 | 870.976 | 1641.269 | 1757.734 | — | 3488.904 | 2 | 0 | 2 | pass |
| answer | en-US | 203.926 | — | — | — | 880.336 | 900.858 | 0 | 1 | 0 | fail |
| answer | ja-JP | 230.246 | — | — | — | 1094.826 | 1105.472 | 0 | 1 | 0 | fail |
| scroll | en-US | 171.448 | — | — | — | — | 706.877 | 0 | 0 | 0 | fail |
| scroll | ja-JP | 222.418 | — | — | — | — | 858.333 | 0 | 0 | 0 | fail |
| find | en-US | 209.467 | 932.307 | 1720.565 | 1845.846 | — | 2371.817 | 0 | 0 | 0 | pass |
| find | ja-JP | 236.491 | 830.757 | 1618.67 | 1741.62 | — | 2279.682 | 0 | 0 | 0 | pass |
| click | en-US | 221.082 | 850.383 | 1617.504 | 1835.257 | — | 2355.133 | 2 | 0 | 2 | pass |
| click | ja-JP | 228.45 | 1046.844 | 1814.653 | 2032.097 | — | 2537.064 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 366.028 | 960.395 | 1736.959 | 1952.304 | — | 2468.365 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 293.875 | 947.927 | 1656.256 | 1876.691 | — | 2361.921 | 0 | 0 | 0 | pass |

- fixture or operation mismatch

- unsupported_in_background

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1633.055 / 1757.734 | 2058 | Freefall stub · speech end to action |
| answer | 880.336 / 1094.826 | 2120 | Freefall stub · speech end to answer |
| scroll | — / — | 878 | Freefall stub · speech end to action |
| scroll | — / — | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1845.846 / 1741.62 | 2088 | Freefall stub · speech end to action |
| click | 1835.257 / 2032.097 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1952.304 / 1876.691 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
