# hrns desktop voice · offline · 2026-12-17T03:37:20.227405+09:00

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 707901b618559dc3ec056be8dbce646067be4f51 (working tree build)
Binary SHA-256 `ed30051f92213c50581d44499866a8f1970255bb2bc461be8b28102c9558b3b8`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. Real macOS Speech and AppKit when available. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 206.948 | 778.441 | 1036.863 | 1152.929 | — | 3034.502 | 2 | 0 | 2 | pass |
| search | ja-JP | 381.348 | 1029.233 | 1290.831 | 1408.221 | — | 3324.783 | 2 | 0 | 2 | pass |
| answer | en-US | 242.773 | — | — | — | 818.514 | 829.544 | 0 | 1 | 0 | pass |
| answer | ja-JP | 247.054 | — | — | — | 825.252 | 838.194 | 0 | 1 | 0 | pass |
| scroll | en-US | 202.317 | 1064.635 | 1434.117 | 1618.34 | — | 2503.501 | 0 | 0 | 0 | pass |
| scroll | ja-JP | 267.803 | 794.059 | 1077.559 | 1216.073 | — | 1928.932 | 0 | 0 | 0 | pass |
| find | en-US | 199.101 | 1121.163 | 1401.154 | 1579.03 | — | 2259.942 | 0 | 0 | 0 | pass |
| find | ja-JP | 297.801 | 826.72 | 1095.595 | 1234.079 | — | 1888.737 | 0 | 0 | 0 | pass |
| click | en-US | 227.648 | 776.723 | 1293.803 | 1508.009 | — | 2175.385 | 2 | 0 | 2 | pass |
| click | ja-JP | 214.616 | 769.384 | 1283.603 | 1499.768 | — | 2160.221 | 2 | 0 | 2 | pass |
| exact-label click | en-US | 167.926 | 769.943 | 1285.203 | 1505.131 | — | 2162.595 | 0 | 0 | 0 | pass |
| exact-label click | ja-JP | 307.089 | 850.487 | 1364.662 | 1578.941 | — | 2226.0 | 0 | 0 | 0 | pass |

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | 1152.929 / 1408.221 | 2058 | Freefall stub · speech end to action |
| answer | 818.514 / 825.252 | 2120 | Freefall stub · speech end to answer |
| scroll | 1618.34 / 1216.073 | 878 | Freefall stub · speech end to action |
| scroll | 1618.34 / 1216.073 | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | 1579.03 / 1234.079 | 2088 | Freefall stub · speech end to action |
| click | 1508.009 / 1499.768 | 2454 | Freefall stub · speech end to action |
| exact-label click | 1505.131 / 1578.941 | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
