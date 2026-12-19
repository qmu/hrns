# hrns desktop text v3 · background · live · vm · 2026-12-19T12:25:32.612908+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3db45b2d0122af556a203e097ac5f89593167702
Binary SHA-256 `30b5ae2c614f072f42898699060743654ff264f7868aac58a1382088cccc0126`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 3015.304 | — | — | — | 3033.128 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 900.223 | — | — | — | 962.686 | 1 | 0 | 1 | fail |
| L4-2 | en-US | — | 4616.142 | 9145.24 | 9272.84 | — | 29481.656 | 4 | 5 | 0 | fail |
| L4-2 | ja-JP | — | 5056.798 | 10004.132 | 10129.376 | — | 36901.973 | 4 | 5 | 0 | fail |
| L4-3 | en-US | — | — | — | — | — | 966.288 | 1 | 0 | 0 | fail |
| L4-3 | ja-JP | — | — | — | — | — | 921.762 | 1 | 0 | 0 | fail |
| L4-4 | en-US | — | 3183.797 | — | — | — | 14813.961 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 3615.057 | 17270.215 | 17496.473 | — | 18567.684 | 3 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 9025.477 | 9059.681 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 5736.252 | 5748.246 | 0 | 1 | 0 | pass |

- confirmation_required

- unsupported_background
