# hrns desktop text v3 · background · live · vm · 2026-12-19T10:51:05.049163+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 7e081b09ad64a98ac0583aa14ae98b49087dd3fb
Binary SHA-256 `81d1d9da6121c6382e926b1e61d5c2d127b28ae9308994105ae268d3d529bc12`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 5901.331 | 10412.83 | 10551.756 | — | 46539.551 | 14 | 9 | 10 | fail |
| L3-1 | ja-JP | — | 6068.822 | 13579.163 | 13733.219 | — | 74268.633 | 16 | 15 | 12 | fail |
| L3-2 | en-US | — | 3695.711 | 7581.675 | 7722.498 | — | 28557.492 | 4 | 4 | 0 | fail |
| L3-2 | ja-JP | — | 4257.425 | 8443.363 | 8585.386 | — | 29697.575 | 4 | 4 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 4904.097 | 4927.997 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 4794.754 | 4817.731 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | 8720.153 | 8740.513 | 0 | 1 | 1 | pass |
| L3-4 | ja-JP | — | — | — | — | 4584.576 | 4599.625 | 0 | 1 | 1 | pass |
| L3-5 | en-US | — | 3489.049 | 7449.593 | 7597.045 | — | 31048.632 | 7 | 6 | 0 | fail |
| L3-5 | ja-JP | — | 4196.068 | 7503.313 | 7657.524 | — | 36933.009 | 7 | 6 | 0 | fail |
| L3-6 | en-US | — | 756.519 | — | — | — | 773.483 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 730.641 | — | — | — | 742.651 | 1 | 0 | 0 | pass |

- actor_timeout

- completion_unconfirmed

- unsupported_background
