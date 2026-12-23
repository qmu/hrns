# hrns desktop text v4 · background · live · vm · 2026-12-23T12:24:55.938086+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 4380.08 | 8133.247 | 8529.218 | — | 30879.24 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2033.513 | 5110.715 | 5508.577 | — | 35094.984 | 6 | 2 | 7 | pass | True | False |
| L4-2 | en-US | — | 7003.408 | 7313.162 | 7447.203 | — | 30646.16 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 5265.758 | 5569.709 | 5706.427 | — | 59512.267 | 7 | 2 | 5 | pass | True | False |
| L4-3 | en-US | — | 5955.104 | 7439.832 | 7702.686 | — | 20692.63 | 3 | 1 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 2564.437 | 4493.921 | 4756.842 | — | 26199.066 | 4 | 1 | 2 | pass | True | False |
| L4-4 | en-US | — | 2202.671 | 4737.167 | 4958.414 | — | 21276.694 | 4 | 2 | 4 | pass | True | False |
| L4-4 | ja-JP | — | 3158.144 | 7251.428 | 7487.931 | — | 24406.213 | 4 | 2 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2229.136 | 2242.089 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1955.398 | 1969.981 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
