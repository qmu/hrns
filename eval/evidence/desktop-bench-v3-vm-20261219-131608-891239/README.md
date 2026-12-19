# hrns desktop text v3 · background · live · vm · 2026-12-19T04:18:56.463830+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ad786e391bee5001579d094603667cb1ef7e2e03
Binary SHA-256 `aa0bdd67229be0b314045d0063b4fc8eddaf28528a9673f053fdc762156276d4`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | 18346.06 | 1 | 1 | 0 | fail |
| L3-1 | ja-JP | — | — | — | — | — | 7709.692 | 1 | 1 | 0 | fail |
| L3-2 | en-US | — | 3983.797 | 8448.255 | 8572.107 | — | 12726.015 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-3 | en-US | — | — | — | — | 4267.248 | 4280.997 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 5141.336 | 5154.955 | 0 | 1 | 1 | fail |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | — | — | — | — | 1208.685 | 1 | 0 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 765.285 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 1192.19 | — | — | — | 1214.167 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 869.455 | 1 | 0 | 0 | fail |

- actor_timeout

- confirmation_required

- native state or operation mismatch

- unsupported_background
