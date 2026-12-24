# hrns desktop text v4 · background · live · vm · 2026-12-24T00:08:28.365900+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 328c9e02182adc5627dbd64548f69ef2025092bc
Binary SHA-256 `d3364507b306517d23e12a4a614b710ba28bb329082d0c35b1a6b1f5fa8bde18`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3765.155 | 4174.301 | 4355.274 | 18623.137 | 18683.802 | 5 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 3828.547 | 4254.365 | 4413.097 | 18248.638 | 18269.381 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 13791.555 | 14075.896 | 14224.838 | — | 23868.239 | 5 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 16738.264 | 17022.097 | 17180.403 | — | 33421.391 | 8 | 1 | 3 | pass | True | False |
| L5-3 | en-US | — | 2095.163 | 2546.113 | 2694.181 | 11653.695 | 11726.727 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 2507.183 | 2961.147 | 3107.254 | 28894.261 | 28928.715 | 8 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 1819.982 | 3925.979 | 4153.418 | 22936.2 | 22955.517 | 17 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 1469.482 | 3096.8 | 3332.249 | 18695.729 | 18708.645 | 15 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 2416.167 | 2746.943 | 2897.713 | — | 6801.844 | 3 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3030.479 | 3358.72 | 3508.929 | — | 7501.885 | 3 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
