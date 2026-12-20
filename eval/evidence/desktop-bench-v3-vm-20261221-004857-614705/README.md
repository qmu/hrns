# hrns desktop text v3 · background · live · vm · 2026-12-20T15:52:05.963442+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 88c72956e9009a5f5c160bac6a52b51beb26dc29
Binary SHA-256 `090d3fbd6f23825eb38693721419b7c6a0b5cb313f856263f17d245cb6531f4d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1344.021 | 2416.27 | 2822.612 | — | 4338.011 | 3 | 1 | 0 | fail |
| L4-1 | ja-JP | — | 877.308 | 1526.811 | 1920.143 | — | 3760.65 | 3 | 1 | 3 | fail |
| L4-2 | en-US | — | 2278.8 | — | — | — | 2635.847 | 1 | 2 | 0 | fail |
| L4-2 | ja-JP | — | 1989.203 | — | — | — | 2270.007 | 1 | 2 | 0 | fail |
| L4-3 | en-US | — | 1459.915 | 2177.015 | — | — | 3574.627 | 3 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 1636.667 | 2351.836 | 3464.66 | — | 4270.812 | 4 | 0 | 0 | pass |
| L4-4 | en-US | — | 1825.939 | — | — | — | 2114.044 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 1809.984 | — | — | — | 2146.689 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 2039.396 | 2057.672 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 2614.772 | 2635.863 | 0 | 1 | 0 | pass |

- confirmation_required

- native state or operation mismatch

- unsupported_background
