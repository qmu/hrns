# hrns desktop text v3 · background · offline · vm · 2026-12-19T10:32:59.182832+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 7e081b09ad64a98ac0583aa14ae98b49087dd3fb
Binary SHA-256 `81d1d9da6121c6382e926b1e61d5c2d127b28ae9308994105ae268d3d529bc12`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 692.668 | 1558.28 | 1703.694 | — | 16761.25 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 555.805 | 1248.339 | 1391.169 | — | 16141.518 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | 561.13 | 1190.768 | 1324.789 | — | 3246.513 | 3 | 0 | 0 | fail |
| L3-2 | ja-JP | — | 470.17 | 1102.454 | 1235.517 | — | 3292.876 | 3 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 818.203 | 830.232 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 812.255 | 824.028 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 1431.064 | 1444.472 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 1016.393 | 1030.109 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 761.578 | 1305.949 | 1450.438 | — | 5391.577 | 5 | 0 | 0 | pass |
| L3-5 | ja-JP | — | 693.526 | 1237.622 | 1428.804 | — | 6169.2 | 5 | 0 | 0 | pass |
| L3-6 | en-US | — | 1489.769 | — | — | — | 1544.812 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 1162.418 | — | — | — | 1207.419 | 1 | 0 | 0 | pass |

- native state or operation mismatch
