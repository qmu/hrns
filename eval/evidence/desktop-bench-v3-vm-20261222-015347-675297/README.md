# hrns desktop text v3 · background · live · vm · 2026-12-21T16:57:04.796535+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c5ea78fce02f649ff4fa3dafdebda61a9c94b55e
Binary SHA-256 `012c71f917bc1e968073cdce640d9dc7ac97e240deb6e47d2f0a453c995cc2ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 3942.529 | 4881.422 | 5298.909 | — | 13639.925 | 6 | 2 | 0 | pass |
| L4-1 | ja-JP | — | 1110.034 | 1760.433 | 2156.274 | — | 10779.391 | 6 | 2 | 5 | pass |
| L4-2 | en-US | — | 2724.259 | 4835.08 | 4974.246 | — | 20333.777 | 5 | 7 | 0 | fail |
| L4-2 | ja-JP | — | 2496.15 | 4688.652 | 4818.436 | — | 16498.482 | 5 | 7 | 0 | fail |
| L4-3 | en-US | — | 623.121 | 1339.389 | 1587.327 | — | 2409.876 | 2 | 0 | 0 | pass |
| L4-3 | ja-JP | — | 738.691 | 1454.367 | 1702.164 | — | 2412.287 | 2 | 0 | 0 | pass |
| L4-4 | en-US | — | 1760.694 | — | — | — | 6399.301 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 2273.339 | — | — | — | 6567.172 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 1974.373 | 1990.378 | 0 | 1 | 0 | fail |
| L4-5 | ja-JP | — | — | — | — | 1900.693 | 1920.337 | 0 | 1 | 0 | pass |

- confirmation_required

- effect_not_observed

- native state or operation mismatch
