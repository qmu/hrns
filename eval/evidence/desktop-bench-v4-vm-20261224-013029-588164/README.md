# hrns desktop text v4 · background · offline · vm · 2026-12-23T16:30:56.072411+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 1310.371 | 1752.833 | 1933.659 | — | 13620.57 | 13 | 0 | 12 | pass | True | False |
| L3-1 | ja-JP | — | 682.28 | 1122.975 | 1281.815 | — | 12632.777 | 13 | 0 | 12 | pass | True | False |
| L3-2 | en-US | — | 838.759 | 1205.741 | 1348.983 | — | 3066.242 | 2 | 0 | 2 | fail | False | False |
| L3-2 | ja-JP | — | 489.331 | 866.294 | 1023.057 | — | 2772.279 | 2 | 0 | 2 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 809.17 | 820.967 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 727.436 | 739.176 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 1464.716 | 1485.762 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 1011.631 | 1027.141 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 504.6 | 796.164 | 941.367 | — | 3680.016 | 4 | 1 | 3 | pass | True | False |
| L3-5 | ja-JP | — | 499.178 | 781.663 | 931.387 | — | 3624.059 | 4 | 1 | 3 | pass | True | False |
| L3-6 | en-US | — | 478.608 | — | — | — | 492.451 | 1 | 0 | 1 | pass | — | False |
| L3-6 | ja-JP | — | 460.851 | — | — | — | 472.581 | 1 | 0 | 1 | pass | — | False |

State success 8/10 measured. Verifier rejected 0/8 state successes.

- unsupported_background
