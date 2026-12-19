# hrns desktop text v3 · background · live · vm · 2026-12-19T13:54:11.302686+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 97fdfd077dfb5f86d1b4b595b610a4e7a18223d0
Binary SHA-256 `8f083127dcf30eb920198c2099f0a1da5e0420bb405232d7b51905c27a5a18a7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 4455.498 | — | — | — | 4487.756 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 1545.621 | — | — | — | 1594.061 | 1 | 0 | 1 | fail |
| L4-2 | en-US | — | 15146.328 | 20838.516 | 20977.307 | — | 69682.74 | 7 | 8 | 0 | pass |
| L4-2 | ja-JP | — | 4282.874 | 10028.196 | 10164.811 | — | 52993.716 | 6 | 7 | 0 | fail |
| L4-3 | en-US | — | 598.13 | — | — | — | 609.754 | 1 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 678.348 | — | — | — | 689.514 | 1 | 0 | 0 | fail |
| L4-4 | en-US | — | 4358.504 | — | — | — | 14565.335 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 3491.524 | — | — | — | 18533.64 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 5406.403 | 5420.743 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 7115.237 | 7135.786 | 0 | 1 | 0 | pass |

- actor_timeout

- confirmation_required
