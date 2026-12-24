# hrns desktop text v4 · background · live · vm · 2026-12-24T00:19:20.143038+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2124.243 | 2522.96 | 2922.494 | 8741.74 | 8756.422 | 5 | 0 | 1 | pass | True | False |
| L4-1 | ja-JP | — | 2892.425 | 5014.225 | 5415.924 | — | 40737.303 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 1602.877 | 1918.291 | 2057.907 | 10551.931 | 10573.16 | 7 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1189.841 | 1493.406 | 1621.501 | 9621.856 | 9640.377 | 7 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 1307.461 | 1772.682 | 2988.528 | 5463.274 | 5482.545 | 4 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | 1505.205 | 1972.218 | 3117.087 | 6907.634 | 6925.546 | 4 | 0 | 0 | pass | True | False |
| L4-4 | en-US | — | 1690.431 | 2102.476 | 2340.393 | 9066.016 | 9085.616 | 5 | 0 | 0 | pass | True | False |
| L4-4 | ja-JP | — | 1740.808 | 2149.838 | 2394.832 | 9280.952 | 9298.312 | 5 | 0 | 0 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 3432.977 | 3452.66 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1827.941 | 1849.739 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
