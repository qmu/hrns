# hrns desktop text v4 · background · live · vm · 2026-12-22T17:31:50.106800+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 2271ed7c6b91218ec76ae4cbc38094ac75c5ba44
Binary SHA-256 `30f4c622d7916738afe4239f41b5971b626b13d46dfc7bf2d723525c27e5cb5d`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2640.398 | 3037.303 | 3440.163 | — | 15470.941 | 6 | 0 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 1957.15 | 2357.44 | 2744.94 | — | 16063.763 | 6 | 0 | 7 | pass | True | False |
| L4-2 | en-US | — | 1997.762 | 2321.291 | 2455.196 | — | 11626.744 | 4 | 0 | 3 | pass | True | False |
| L4-2 | ja-JP | — | 2517.186 | 2823.196 | 2956.285 | — | 10658.603 | 4 | 0 | 3 | pass | True | False |
| L4-3 | en-US | — | 1443.667 | 1908.341 | 2151.02 | — | 5083.342 | 2 | 0 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 1871.931 | 2335.64 | 2589.893 | — | 5376.672 | 2 | 0 | 1 | pass | True | False |
| L4-4 | en-US | — | 1493.391 | 1918.158 | 2145.491 | — | 8142.403 | 3 | 0 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 1383.391 | 1811.682 | 2035.856 | — | 8152.673 | 3 | 0 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2031.925 | 2049.885 | 0 | 1 | 0 | fail | False | False |
| L4-5 | ja-JP | — | — | — | — | 2189.788 | 2213.455 | 0 | 1 | 0 | fail | False | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- native state or operation mismatch
