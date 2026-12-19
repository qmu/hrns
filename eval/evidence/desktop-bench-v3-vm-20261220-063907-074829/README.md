# hrns desktop text v3 · background + drive · offline · vm · 2026-12-19T21:41:47.557440+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ae9ddea3c01cd136ccf959a819e8921d3d2bfd45
Binary SHA-256 `29abc99862ed4647e1e7fc7601f38a2c0ad671ce3e381d1c094d6b8c594c923c`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1398.45 | 1405.842 | 2100.492 | — | 9835.235 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1761.658 | 1763.575 | 1906.582 | — | 9829.73 | 20 | 0 | 0 | fail (state or operation mismatch) |
| L7-2 (background) | en-US | — | 501.632 | 515.098 | 657.849 | — | 3849.335 | 6 | 0 | 0 | fail (unsupported_streaming_text) |
| L7-2 (background) | ja-JP | — | 492.266 | 507.347 | 652.473 | — | 3612.596 | 6 | 0 | 0 | fail (unsupported_streaming_text) |
| L7-3 (background) | en-US | — | 9253.523 | 9263.328 | 9486.949 | — | 9934.735 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 7018.649 | 7018.974 | 7247.919 | — | 7714.839 | 8 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | — | — | — | — | 465.827 | 1 | 0 | 1 | fail (invalid_target) |
| L7-4 (drive) | ja-JP | — | — | — | — | — | 450.509 | 1 | 0 | 1 | fail (invalid_target) |
| L7-5 (drive) | en-US | — | 513.667 | 541.086 | 685.269 | — | 5501.087 | 12 | 0 | 8 | pass |
| L7-5 (drive) | ja-JP | — | 468.576 | 506.748 | 662.884 | — | 5327.061 | 12 | 0 | 10 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2100.492 | 2755.143 | 846.202 | 1025.928 | 9835.235 | — | — | — |
| L7-1 | ja-JP | 1906.582 | 2547.158 | 810.298 | 1078.428 | 9829.73 | — | — | — |
| L7-2 | en-US | — | — | 1082.829 | 1145.836 | 3849.335 | — | — | — |
| L7-2 | ja-JP | — | — | 928.041 | 1115.125 | 3612.596 | — | — | — |
| L7-3 | en-US | 9486.949 | 9925.119 | 1083.643 | 1147.002 | 9934.735 | — | 381.52 | — |
| L7-3 | ja-JP | 7247.919 | 7704.745 | 1086.876 | 1149.382 | 7714.839 | — | 1138.56 | — |
| L7-4 | en-US | — | — | 213.792 | 213.792 | 465.827 | — | — | — |
| L7-4 | ja-JP | — | — | 194.789 | 194.789 | 450.509 | — | — | — |
| L7-5 | en-US | 685.269 | 1351.623 | 927.287 | 1033.536 | 5501.087 | — | — | 54.03 |
| L7-5 | ja-JP | 662.884 | 1186.099 | 918.885 | 952.266 | 5327.061 | — | — | 52.896 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- invalid_target

- state or operation mismatch

- unsupported_streaming_text
