# hrns desktop text v4 · background + drive · offline · vm · 2026-12-23T18:35:55.981995+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision df0fe5a2d98b7d470154dc9dfb97d3abb5aa42dc
Binary SHA-256 `1597e1a6c494d429d6b1e274626183d9fa9b5dba7a26ea199d2210ffd842d2a1`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1358.744 | 1359.327 | 1580.767 | — | 9443.977 | 14 | 1 | 2 | pass | True | False |
| L7-1 (background) | ja-JP | — | 1925.369 | 1925.96 | 2095.384 | — | 9809.208 | 14 | 1 | 2 | pass | True | False |
| L7-2 (background) | en-US | — | 638.447 | 697.024 | 854.451 | 10413.222 | 10427.974 | 9 | 3 | 3 | pass | True | False |
| L7-2 (background) | ja-JP | — | 475.374 | 519.932 | 663.843 | 10281.775 | 10296.974 | 9 | 3 | 3 | pass | True | False |
| L7-3 (background) | en-US | — | 9293.19 | 9309.52 | 9580.868 | — | 10341.73 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6156.638 | 6170.665 | 6456.821 | — | 6952.971 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 538.275 | 586.923 | 805.182 | — | 3604.85 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 532.835 | 614.828 | 814.761 | — | 3815.818 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 621.555 | 661.201 | 878.598 | — | 5682.941 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 679.443 | 742.278 | 942.367 | — | 6121.217 | 7 | 0 | 6 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1580.767 | 2136.257 | 880.282 | 929.384 | 9443.977 | — | — | — |
| L7-1 | ja-JP | 2095.384 | 2614.212 | 794.283 | 925.721 | 9809.208 | — | — | — |
| L7-2 | en-US | -9154.925 | -6884.88 | 2788.076 | 3961.248 | 10427.974 | 418.598 | — | — |
| L7-2 | ja-JP | -9337.284 | -6914.44 | 2825.765 | 4059.859 | 10296.974 | 295.847 | — | — |
| L7-3 | en-US | 9580.868 | 10326.996 | 1102.638 | 8945.599 | 10341.73 | — | 467.451 | — |
| L7-3 | ja-JP | 6456.821 | 6937.903 | 847.383 | 5788.468 | 6952.971 | — | 354.623 | — |
| L7-4 | en-US | 805.182 | 1538.312 | 1136.758 | 1257.31 | 3604.85 | — | — | — |
| L7-4 | ja-JP | 814.761 | 1735.891 | 1132.95 | 1454.567 | 3815.818 | — | — | — |
| L7-5 | en-US | 878.598 | 1596.959 | 860.069 | 1225.405 | 5682.941 | — | — | 69.694 |
| L7-5 | ja-JP | 942.367 | 1701.127 | 924.034 | 1305.308 | 6121.217 | — | — | 59.113 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
