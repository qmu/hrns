# hrns desktop text v3 · background · offline · vm · 2026-12-19T17:37:09.780219+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29cd2bc73f4cb713d33ec9d05dfd87f83e146440
Binary SHA-256 `443fc5d3e15f37e85117e5fe9692193e3bca36ff5fddc1db3c42dc4419c1f0ee`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1208.051 | 1218.988 | 1927.939 | — | 11575.439 | 24 | 1 | 0 | fail |
| L5-1 | ja-JP | — | 1495.542 | 1502.254 | 1650.725 | — | 11122.189 | 24 | 1 | 0 | fail |
| L5-2 | en-US | — | 1142.82 | 1145.31 | 1284.49 | — | 4405.057 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1158.584 | 1158.936 | 1301.254 | — | 4301.696 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L5-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L5-4 | en-US | — | 547.318 | 548.061 | 735.691 | — | 7096.06 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 488.056 | 499.363 | 643.46 | — | 6042.285 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 800.767 | 801.128 | 931.722 | — | 2842.373 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 739.051 | 745.92 | 879.283 | — | 2802.789 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait

- calculator_bypassed_or_wrong_history
