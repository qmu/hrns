# hrns desktop text v3 · background · offline · vm · 2026-12-19T21:00:41.899816+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6dafcd40e0a27c8d3c992c1d1d38e3b4ff956ab5
Binary SHA-256 `0af01dac1d990b5fadb35f95433d3aaced7e1885aca5948f565e985cd604c08d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 696.711 | 1388.671 | 1532.852 | — | 15062.54 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 1019.009 | 1709.507 | 1850.585 | — | 14516.795 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | 479.165 | 1105.092 | 1236.011 | — | 3251.047 | 2 | 0 | 0 | fail |
| L3-2 | ja-JP | — | 392.231 | 1020.835 | 1156.678 | — | 3114.434 | 2 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 733.562 | 744.549 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 689.059 | 699.383 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 1331.465 | 1346.828 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 898.73 | 909.769 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 504.209 | 1046.28 | 1191.73 | — | 4579.671 | 5 | 0 | 0 | pass |
| L3-5 | ja-JP | — | 498.13 | 1031.939 | 1171.973 | — | 4529.962 | 5 | 0 | 0 | pass |
| L3-6 | en-US | — | 446.935 | — | — | — | 458.869 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 465.197 | — | — | — | 493.78 | 1 | 0 | 0 | pass |

- unsupported_background
