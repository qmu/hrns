# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T11:27:02.527704+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f7e9c08e21b4e6694824173a0b12705750ce78a
Binary SHA-256 `ea54e27d9076b6632f9c58d01f48b65ed864349f0f114054913674ab20840717`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1418.279 | 1426.226 | 1614.302 | — | 12170.748 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 2482.593 | 2488.07 | 3126.102 | — | 21288.967 | 16 | 1 | 2 | fail (unsupported_background) | — | False |
| L7-2 (background) | en-US | — | 772.378 | 816.58 | 1005.42 | 10310.384 | 10324.312 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 532.371 | 573.512 | 717.35 | 10378.362 | 10402.863 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9204.466 | 9221.769 | 9488.251 | — | 9932.647 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6286.664 | 6300.81 | 6578.229 | — | 7030.257 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 914.361 | 981.553 | 1232.953 | — | 4762.639 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 769.459 | 969.461 | 1388.17 | — | 4919.859 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 1591.723 | 1708.844 | 2074.713 | — | 10318.044 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 953.072 | 1004.048 | 1303.493 | — | 7166.817 | 7 | 0 | 6 | pass | True | False |

State success 9/9 measured. Verifier rejected 0/9 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1614.302 | 2271.851 | 1080.067 | 1210.95 | 12170.748 | — | — | — |
| L7-1 | ja-JP | 3126.102 | 4257.941 | 1502.525 | 2264.416 | 21288.967 | — | — | — |
| L7-2 | en-US | -9002.84 | -6859.7 | 2697.196 | 3972.213 | 10324.312 | 316.052 | — | — |
| L7-2 | ja-JP | -9283.572 | -6822.756 | 2893.333 | 3989.777 | 10402.863 | 401.941 | — | — |
| L7-3 | en-US | 9488.251 | 9918.245 | 782.884 | 8656.121 | 9932.647 | — | 378.516 | — |
| L7-3 | ja-JP | 6578.229 | 7012.724 | 809.256 | 5854.736 | 7030.257 | — | 472.165 | — |
| L7-4 | en-US | 1232.953 | 2131.137 | 1479.816 | 1744.73 | 4762.639 | — | — | — |
| L7-4 | ja-JP | 1388.17 | 2421.164 | 1312.421 | 2063.23 | 4919.859 | — | — | — |
| L7-5 | en-US | 2074.713 | 2810.52 | 1488.378 | 2121.252 | 10318.044 | — | — | 97.22 |
| L7-5 | ja-JP | 1303.493 | 1938.726 | 1093.6 | 1444.534 | 7166.817 | — | — | 63.662 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_background
