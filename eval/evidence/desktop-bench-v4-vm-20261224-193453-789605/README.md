# hrns desktop text v4 · background · live · vm · 2026-12-24T10:35:22.930936+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1631.305 | 2031.767 | 2439.259 | 8380.539 | 8403.05 | 5 | 0 | 1 | pass | True | False |
| L4-1 | ja-JP | — | 2134.266 | 2531.428 | 2933.428 | 9575.554 | 9587.966 | 5 | 0 | 4 | pass | True | False |
| L4-2 | en-US | — | 2045.613 | 2356.391 | 2489.831 | 11801.47 | 11812.009 | 7 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1468.705 | 1771.636 | 1914.624 | 10501.8 | 10520.567 | 7 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 1587.42 | 2050.555 | 3510.856 | 5544.452 | 5555.618 | 4 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | 1496.37 | 1960.977 | 5115.188 | 9480.078 | 9497.936 | 5 | 0 | 0 | pass | True | False |
| L4-4 | en-US | — | 1848.356 | 2256.775 | 2484.259 | 10872.751 | 10890.769 | 5 | 0 | 0 | pass | True | False |
| L4-4 | ja-JP | — | 1978.269 | 2385.298 | 2624.51 | 12157.516 | 12170.249 | 6 | 0 | 0 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2372.138 | 2393.153 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1769.187 | 1785.58 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
