# hrns desktop text v3 · background · live · vm · 2026-12-19T07:05:59.532839+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c80e147a8526b7b01397784a77c4ee80c95d5f13
Binary SHA-256 `172e2235a5d4a8bcb18d582ebf6090ce5a5c55e05b0337dde8d115f86d9878fe`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | 6156.602 | 11503.722 | 11640.534 | — | 73980.399 | 18 | 15 | 15 | fail |
| L3-1 | ja-JP | — | 6861.681 | 11947.997 | 12081.848 | — | 78218.606 | 18 | 16 | 15 | fail |
| L3-2 | en-US | — | — | — | — | — | 4826.604 | 1 | 1 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | 3719.005 | 1 | 1 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 6031.491 | 6064.931 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5826.896 | 5858.593 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | 10921.393 | 0 | 1 | 0 | fail |
| L3-4 | ja-JP | — | — | — | — | — | 11690.126 | 0 | 1 | 0 | fail |
| L3-5 | en-US | — | 4423.563 | 8498.161 | 8626.704 | — | 18416.235 | 3 | 4 | 0 | fail |
| L3-5 | ja-JP | — | 9024.721 | 13480.771 | 13605.637 | — | 22384.791 | 3 | 4 | 0 | fail |
| L3-6 | en-US | — | 687.676 | — | — | — | 699.647 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 1432.226 | — | — | — | 1449.178 | 1 | 0 | 0 | pass |

- actor_stopped

- focus_mismatch

- unsupported_background
