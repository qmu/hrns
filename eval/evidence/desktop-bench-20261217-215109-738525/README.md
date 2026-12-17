# hrns desktop voice v2 · background · live · 2026-12-17T21:51:09.738525+09:00

Background trials require an inactive fixture and AX-only dispatch. Find and scroll grade the visible field and list position. Drive retains the raw key checks. Keep versions and modes separate.

Apple M1 Ultra · macOS-27.2.1-arm64-arm-64bit-Mach-O · 84a4ce40e578886a33f28dcc8f4b8d8f4a225d3d (working tree build)
Binary SHA-256 `5dda3acc989ae81841384c2397874b6e6d3af0d5abc63232420e1a8229bd0ffc`

One cold trial per language and scenario, including skips and failures. All clocks are milliseconds from submitting the endpoint-trimmed WAV to on-device Speech. The last voiced 20 ms block has peak amplitude ≥256 in 16-bit PCM. File recognition processes the complete utterance after that point. There is no live microphone, streaming overlap or silence detector.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| search | en-US | 220.277 | — | — | — | — | 803.319 | 0 | 0 | 0 | fail |
| search | ja-JP | 304.952 | — | — | — | — | 880.393 | 0 | 0 | 0 | fail |
| answer | en-US | 184.916 | — | — | — | — | — | 0 | 0 | — | fail |
| answer | ja-JP | 227.735 | — | — | — | — | — | 0 | 0 | — | fail |
| scroll | en-US | 164.521 | — | — | — | — | 666.127 | 0 | 0 | 0 | fail |
| scroll | ja-JP | 214.184 | — | — | — | — | 782.058 | 0 | 0 | 0 | fail |
| find | en-US | 178.266 | — | — | — | — | 685.268 | 0 | 0 | 0 | fail |
| find | ja-JP | 234.804 | — | — | — | — | 765.525 | 0 | 0 | 0 | fail |
| click | en-US | 222.365 | — | — | — | — | 776.852 | 0 | 0 | 0 | fail |
| click | ja-JP | 214.237 | — | — | — | — | 764.984 | 0 | 0 | 0 | fail |
| exact-label click | en-US | 166.995 | — | — | — | — | 654.963 | 0 | 0 | 0 | fail |
| exact-label click | ja-JP | 265.852 | — | — | — | — | 768.532 | 0 | 0 | 0 | fail |

- screen_locked

## Published comparisons

Different clocks, workloads and hardware prevent a speed ranking. hrns shows individual English / Japanese trials. Freefall shows quiet-screen after-change medians over 30 simulated trials on M1 Pro, Darwin 25.6.0. Its stubs use 300 ms STT, 1200 ms planner, 400 ms safety, ±15% jitter and a 20 ms simulated client acknowledgement. Its non-browser find uses the planner.

| Scenario | hrns ms | Published ms | Endpoint and conditions |
|---|---:|---:|---|
| search | — / — | 2058 | Freefall stub · speech end to action |
| answer | — / — | 2120 | Freefall stub · speech end to answer |
| scroll | — / — | 878 | Freefall stub · speech end to action |
| scroll | — / — | 266 | Opensky · M3 Max · warm local Whisper, no model, last voiced block to changed offscreen pixels |
| find | — / — | 2088 | Freefall stub · speech end to action |
| click | — / — | 2454 | Freefall stub · speech end to action |
| exact-label click | — / — | 0.14–0.40 | OpenSkydive · M4 Pro · six exact matches, no planner, 10 repeats each. Text + controls ready to virtual dispatch, correct medians only |
| changing screen | — | 1310 / 1160 | Opensky · M3 Max · live Gemini 4 / 3.8 API, 4 trials each, clip end to action ready on simulated desktop |

Sources supplied with the brief: Freefall BENCHMARKS (Quiet screen, after), OpenSkydive routing study (Music player and Practice note), Opensky latency.
