# hrns desktop text v3 · background · offline · vm · 2026-12-19T20:53:14.809356+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6dafcd40e0a27c8d3c992c1d1d38e3b4ff956ab5
Binary SHA-256 `0af01dac1d990b5fadb35f95433d3aaced7e1885aca5948f565e985cd604c08d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 1060.65 | 1071.288 | 1218.762 | — | 11329.446 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 1170.777 | 1176.764 | 1331.926 | — | 10442.869 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1169.354 | 1169.844 | 1302.31 | — | 4380.314 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1185.506 | 1187.577 | 1335.587 | — | 4482.617 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 661.575 | 667.835 | 795.661 | — | 4404.549 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 561.136 | 568.134 | 700.007 | — | 4342.268 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 428.793 | 439.299 | 576.514 | — | 6926.077 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 548.879 | 560.791 | 704.102 | — | 6016.978 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 732.724 | 740.532 | 875.146 | — | 2746.861 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 712.477 | 713.071 | 854.373 | — | 2752.093 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
