# hrns desktop text v3 · background · offline · vm · 2026-12-20T01:24:35.850556+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4f9e044fd2450562b30f01b0c45822eefb0aadd7
Binary SHA-256 `0b7e1af7add09bb594a04800166963560f887c6527b9e27d368e2b7e69c5a88f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 1448.351 | 2136.859 | 2324.428 | — | 16446.077 | 23 | 0 | 12 | pass |
| L3-1 | ja-JP | — | 1176.449 | 1869.203 | 2010.533 | — | 14790.331 | 23 | 0 | 12 | pass |
| L3-2 | en-US | — | 549.216 | 1176.282 | 1308.868 | — | 3371.539 | 2 | 0 | 0 | fail |
| L3-2 | ja-JP | — | 395.115 | 1033.016 | 1167.425 | — | 3071.65 | 2 | 0 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 657.705 | 668.259 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 714.577 | 725.928 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 1365.612 | 1376.92 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 867.954 | 878.714 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 494.2 | 1036.053 | 1180.695 | — | 4637.997 | 5 | 0 | 0 | pass |
| L3-5 | ja-JP | — | 530.016 | 1063.603 | 1205.94 | — | 4645.405 | 5 | 0 | 0 | pass |
| L3-6 | en-US | — | 460.728 | — | — | — | 473.832 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 459.686 | — | — | — | 476.907 | 1 | 0 | 0 | pass |

- unsupported_background
