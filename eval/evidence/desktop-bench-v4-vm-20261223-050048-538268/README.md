# hrns desktop text v4 · background + drive · live · vm · 2026-12-22T20:01:18.427232+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay. Fixed single-tool TUI parent. Desktop decisions and actor use the host proxy.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 15187.096 | 15617.035 | 15794.221 | — | 35010.954 | 10 | 1 | 3 | fail (completion_unconfirmed) | True | True |
| L7-1 (background) | ja-JP | — | 15001.707 | 15421.321 | 15580.409 | — | 35390.064 | 10 | 1 | 3 | fail (completion_unconfirmed) | True | True |
| L7-2 (background) | en-US | — | 2232.049 | 21102.723 | 21246.111 | 34507.76 | 34522.193 | 11 | 5 | 4 | fail (state or operation mismatch) | True | False |
| L7-2 (background) | ja-JP | — | 2001.828 | 22078.63 | 22218.059 | — | 43054.413 | 11 | 4 | 4 | fail (unsupported_background) | — | False |
| L7-3 (background) | en-US | — | 2566.672 | 2974.17 | 9358.001 | — | 9833.811 | 1 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 1492.638 | 1898.188 | 6220.649 | — | 6689.676 | 1 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 6150.473 | 6619.236 | 6814.061 | — | 28695.473 | 6 | 0 | 7 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 5171.864 | 5628.254 | 5817.085 | — | 28553.704 | 6 | 0 | 7 | fail (state or operation mismatch) | False | False |
| L7-5 (drive) | en-US | — | 6312.34 | 6581.349 | 6725.755 | — | 48783.198 | 11 | 0 | 14 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 5738.529 | 6024.065 | 6178.065 | — | 40934.924 | 10 | 0 | 12 | pass | True | False |

State success 8/9 measured. Verifier rejected 2/8 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 15794.221 | 16110.21 | 1552.654 | 4934.994 | 35010.954 | — | — | — |
| L7-1 | ja-JP | 15580.409 | 15855.888 | 1693.283 | 5332.739 | 35390.064 | — | — | — |
| L7-2 | en-US | 11201.211 | 13303.474 | 4455.597 | 11728.813 | 34522.193 | 24477.293 | — | — |
| L7-2 | ja-JP | 12184.509 | 15117.318 | 7980.843 | 13242.522 | 43054.413 | 33020.863 | — | — |
| L7-3 | en-US | 9358.001 | 9813.531 | 9526.21 | 9526.21 | 9833.811 | — | 251.149 | — |
| L7-3 | ja-JP | 6220.649 | 6671.521 | 6366.013 | 6366.013 | 6689.676 | — | 112.457 | — |
| L7-4 | en-US | 6814.061 | 7732.738 | 7484.181 | 13430.692 | 28695.473 | — | — | — |
| L7-4 | ja-JP | 5817.085 | 6573.368 | 9747.414 | 12192.126 | 28553.704 | — | — | — |
| L7-5 | en-US | 6725.755 | 8879.556 | 7424.62 | 9546.195 | 48783.198 | — | — | 177.501 |
| L7-5 | ja-JP | 6178.065 | 8373.135 | 6596.975 | 8387.632 | 40934.924 | — | — | 267.528 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- state or operation mismatch

- unsupported_background
