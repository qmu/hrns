# hrns desktop text v4 · background · live · vm · 2026-12-23T22:10:51.427148+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1800.319 | 2198.865 | 2593.445 | 11009.158 | 11022.814 | 5 | 0 | 1 | pass | True | False |
| L4-1 | ja-JP | — | 2664.419 | 5186.425 | 5576.893 | — | 45006.37 | 7 | 2 | 9 | pass | True | False |
| L4-2 | en-US | — | 1938.811 | 2251.623 | 2391.96 | 11631.223 | 11645.525 | 7 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1598.224 | 1900.147 | 2042.705 | 11605.036 | 11617.121 | 7 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 1818.466 | 2309.997 | 2545.082 | 6566.11 | 6585.353 | 3 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | 2976.996 | 3440.612 | 5215.176 | 10206.977 | 10220.236 | 5 | 0 | 0 | pass | True | False |
| L4-4 | en-US | — | 1733.135 | 2140.148 | 2371.095 | 12118.069 | 12133.066 | 5 | 0 | 0 | pass | True | False |
| L4-4 | ja-JP | — | 2377.388 | 2784.34 | 3029.744 | 11604.528 | 11617.667 | 5 | 0 | 0 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 4007.414 | 4024.401 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1797.93 | 1819.914 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
