# hrns desktop text v4 · background · live · vm · 2026-12-22T20:07:38.956582+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4ebb6c3172e09885cdc8955e3bf3f0304449d966
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2190.748 | 6466.153 | 6865.767 | — | 23918.349 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2954.337 | 7599.726 | 7991.818 | — | 24697.809 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 3624.921 | 3936.692 | 4068.02 | — | 18786.146 | 4 | 2 | 3 | pass | True | False |
| L4-2 | ja-JP | — | 2431.793 | 2736.772 | 2865.859 | — | 15439.814 | 4 | 2 | 3 | pass | True | False |
| L4-3 | en-US | — | 1683.215 | 4835.144 | 5091.159 | — | 8212.928 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 3121.62 | 6211.385 | 6473.98 | — | 9272.972 | 3 | 1 | 2 | pass | True | False |
| L4-4 | en-US | — | 1446.448 | 4183.543 | 4409.372 | — | 12650.691 | 3 | 2 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 1416.813 | 4618.008 | 4850.433 | — | 13761.002 | 3 | 2 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2345.11 | 2356.164 | 0 | 1 | 0 | fail | False | False |
| L4-5 | ja-JP | — | — | — | — | 2144.866 | 2156.978 | 0 | 1 | 0 | fail | False | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- native state or operation mismatch
