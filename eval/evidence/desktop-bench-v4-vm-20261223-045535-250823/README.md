# hrns desktop text v4 · background · live · vm · 2026-12-22T19:56:12.709467+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 9071.493 | 9480.481 | 9664.701 | — | 30182.101 | 9 | 1 | 2 | pass | True | False |
| L5-1 | ja-JP | — | 10989.781 | 11415.563 | 11703.254 | — | 31754.364 | 9 | 1 | 2 | pass | True | False |
| L5-2 | en-US | — | 7449.071 | 7734.173 | 7873.267 | — | 15702.245 | 5 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 6712.406 | 6999.079 | 7144.971 | — | 14008.1 | 5 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 3488.049 | 3940.203 | 4072.315 | — | 13529.136 | 4 | 1 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 3455.815 | 3904.103 | 4042.359 | — | 13784.988 | 4 | 1 | 1 | fail | True | True |
| L5-4 | en-US | — | 1598.346 | 4471.37 | 4614.152 | — | 47134.734 | 10 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 2418.887 | 5177.043 | 5314.724 | — | 41560.278 | 9 | 7 | 8 | pass | True | False |
| L5-5 | en-US | — | 5726.602 | 6054.738 | 6191.388 | — | 14935.879 | 6 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 5116.413 | 5445.89 | 5583.555 | — | 16251.963 | 6 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 2/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed
