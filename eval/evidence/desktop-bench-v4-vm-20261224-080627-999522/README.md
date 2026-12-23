# hrns desktop text v4 · background · live · vm · 2026-12-23T23:06:57.334693+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a2d6d7920dcc52dcee33fc9b229449de15d2aed9
Binary SHA-256 `372c6eaf35bd56fb023e6cd17374ab9feecc6597d74932a21e9383daf4054173`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 4113.272 | 4524.363 | 4703.001 | 20146.537 | 20205.779 | 5 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 4968.877 | 5393.23 | 5559.806 | 20082.038 | 20106.291 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 18125.772 | 18410.008 | 18574.602 | — | 35918.662 | 7 | 1 | 3 | pass | True | False |
| L5-2 | ja-JP | — | 21554.83 | 21841.259 | 21997.096 | — | 36790.603 | 6 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 2731.839 | 3184.801 | 3336.644 | 11945.25 | 11994.29 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 3633.625 | 4084.173 | 4224.136 | 25328.432 | 25366.92 | 9 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 1611.192 | 4747.162 | 4982.529 | 25023.012 | 25039.438 | 17 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2067.847 | 4004.265 | 4235.311 | 22407.262 | 22437.068 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 3398.975 | 3727.165 | 3860.966 | — | 7902.487 | 3 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3497.259 | 3827.28 | 3983.175 | — | 5780.941 | 2 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
