# hrns desktop text v3 · background · live · vm · 2026-12-20T09:27:46.550882+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1f65253b232666cf736278616e66dcfc854ce2a0
Binary SHA-256 `5bd3e77620fb2af64fa5f7adaf2cfbab100ee9f98678f8a06e0f75cad1c757f8`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 4173.508 | 5181.138 | 5590.865 | — | 11648.559 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 1014.772 | 1663.356 | 2073.267 | — | 10969.982 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 1907.253 | 3192.092 | 3324.519 | — | 18818.779 | 7 | 10 | 2 | fail |
| L4-2 | ja-JP | — | 1603.809 | 2752.408 | 2886.133 | — | 14485.353 | 6 | 8 | 0 | fail |
| L4-3 | en-US | — | 750.179 | 1466.364 | — | — | 2807.678 | 3 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 665.255 | 1384.703 | — | — | 2970.242 | 3 | 0 | 0 | fail |
| L4-4 | en-US | — | 1714.102 | 3067.763 | 3294.629 | — | 12367.049 | 6 | 6 | 0 | fail |
| L4-4 | ja-JP | — | 1467.502 | 2925.087 | 3155.049 | — | 13181.738 | 7 | 6 | 2 | pass |
| L4-5 | en-US | — | — | — | — | 1847.591 | 1858.932 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 1774.998 | 1790.382 | 0 | 1 | 0 | fail |

- effect_not_observed

- invalid_actor_command

- native state or operation mismatch

- stopped_before_results

- unsupported_background
