# hrns desktop text v3 · background · live · vm · 2026-12-19T04:23:16.861575+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ad786e391bee5001579d094603667cb1ef7e2e03
Binary SHA-256 `aa0bdd67229be0b314045d0063b4fc8eddaf28528a9673f053fdc762156276d4`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | 6624.301 | 1 | 1 | 0 | fail |
| L3-1 | ja-JP | — | — | — | — | — | 9725.996 | 1 | 1 | 0 | fail |
| L3-2 | en-US | — | 4784.337 | 8741.938 | 8876.303 | — | 17039.254 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-3 | en-US | — | — | — | — | 6849.002 | 6861.265 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6540.881 | 6562.192 | 0 | 1 | 1 | fail |
| L3-4 | en-US | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-4 | ja-JP | — | — | — | — | — | — | 0 | 0 | — | fail |
| L3-5 | en-US | — | 9048.677 | 13056.849 | 13186.735 | — | 24409.083 | 3 | 4 | 0 | fail |
| L3-5 | ja-JP | — | 3554.084 | 7673.262 | 7817.935 | — | 17904.538 | 3 | 4 | 0 | fail |
| L3-6 | en-US | — | 763.62 | — | — | — | 776.975 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | 667.226 | — | — | — | 679.817 | 1 | 0 | 0 | pass |

- native state or operation mismatch

- unsupported_background
