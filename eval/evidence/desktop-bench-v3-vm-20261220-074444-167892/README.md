# hrns desktop text v3 · background · offline · vm · 2026-12-19T22:47:20.950831+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9631631646fb8d51ae539f05794623c061e7c63c
Binary SHA-256 `219cf689e85eaba4f665b63762a93990f77e54495c01efb47f124c2b8fd0f9df`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 2404.482 | 2501.676 | 2903.765 | — | 4351.7 | 5 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 468.359 | 491.973 | 895.276 | — | 2250.362 | 5 | 0 | 4 | fail |
| L4-2 | en-US | — | 616.998 | 627.096 | 769.176 | — | 4764.359 | 5 | 0 | 0 | pass |
| L4-2 | ja-JP | — | 557.12 | 580.875 | 721.007 | — | 4848.927 | 5 | 0 | 0 | pass |
| L4-3 | en-US | — | 1145.893 | 1156.6 | 1380.795 | — | 2175.633 | 3 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 448.301 | 458.943 | 693.016 | — | 1333.661 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 465.795 | 466.22 | 699.286 | — | 3301.628 | 7 | 0 | 2 | pass |
| L4-4 | ja-JP | — | 467.729 | 479.084 | 707.414 | — | 3405.073 | 7 | 0 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 414.274 | 425.105 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 528.877 | 539.511 | 0 | 1 | 0 | pass |

- unsupported_background
