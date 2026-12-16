# hrns desktop voice · offline · 2026-12-17T00:47:15.728435+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · dd74f0014b2aed2faa7d32bf67cde113980da895 (working tree build)
Binary SHA-256 `0208321df9fc58d20446537b06903a1219347761c8a6de07f1bfb7136b63f481`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 239.788 | 737.495 | 995.965 | 1112.836 | — | 2953.28 | 6 | 2 | 5 | pass |
| search | ja-JP | 274.582 | 781.04 | 1037.958 | 1152.66 | — | 3186.552 | 6 | 2 | 5 | pass |
| answer | en-US | 194.094 | — | — | — | 722.421 | 733.165 | 0 | 1 | 1 | pass |
| answer | ja-JP | 202.347 | — | — | — | 775.048 | 785.125 | 0 | 1 | 1 | pass |
| scroll | en-US | 214.676 | 910.947 | 1190.469 | 1325.517 | — | 1969.026 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 375.369 | 945.291 | 1298.813 | 1856.085 | — | 2555.433 | 0 | 0 | 0 | pass |
| find | en-US | 214.094 | 1173.863 | 1448.857 | 1609.569 | — | 2373.617 | 0 | 0 | 0 | pass |
| find | ja-JP | 273.983 | 1009.456 | 1279.105 | 1421.946 | — | 2070.332 | 0 | 0 | 0 | pass |
| click | en-US | 259.643 | 871.775 | 1388.552 | 1602.664 | — | 2284.496 | 3 | 1 | 3 | pass |
| click | ja-JP | 298.323 | 886.719 | 1407.57 | 1623.693 | — | 2274.772 | 3 | 1 | 3 | pass |
| exact-label click | en-US | 182.677 | 731.769 | 1250.434 | 1466.633 | — | 2117.53 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 319.987 | 1016.41 | 1539.717 | 1756.846 | — | 2455.176 | 0 | 0 | 0 | pass |

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1112.836 / 1152.66 | 2058 | Freefall stub · speech end to action |
| answer | 722.421 / 775.048 | 2120 | Freefall stub · speech end to answer |
| scroll | 1325.517 / 1856.085 | 878 | Freefall stub · speech end to action |
| scroll | 1325.517 / 1856.085 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1609.569 / 1421.946 | 2088 | Freefall stub · speech end to action |
| click | 1602.664 / 1623.693 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1466.633 / 1756.846 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
