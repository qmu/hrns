# hrns desktop text v4 · background · offline · vm · 2026-12-22T15:54:56.555612+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 82486ef6a56f162f088addf895284d87fc72517b
Binary SHA-256 `c8245a48d269ae6d29cd1011aefe60008b53edc050d50407ad4d4500a34c2a0e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Offline fixture replies, 0 ms injected delay for both actor and decider. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L3-1 | en-US | — | 2493.193 | 2996.644 | 3182.365 | — | 4483.536 | 2 | 0 | 0 | fail | False | False |
| L3-1 | ja-JP | — | 1371.724 | 1809.88 | 2024.559 | — | 3633.408 | 2 | 0 | 0 | fail | False | False |
| L3-2 | en-US | — | 1844.134 | 2397.216 | 2606.9 | — | 5919.139 | 2 | 0 | 0 | fail | False | False |
| L3-2 | ja-JP | — | 3924.4 | — | — | — | 5547.702 | 1 | 0 | 0 | fail | False | False |
| L3-3 | en-US | — | — | — | — | 1967.233 | 2047.472 | 0 | 1 | 1 | pass | True | False |
| L3-3 | ja-JP | — | — | — | — | 1718.024 | 1750.049 | 0 | 1 | 1 | pass | True | False |
| L3-4 | en-US | — | — | — | — | 2073.744 | 2158.587 | 0 | 1 | 1 | pass | True | False |
| L3-4 | ja-JP | — | — | — | — | 2346.919 | 2438.39 | 0 | 1 | 1 | pass | True | False |
| L3-5 | en-US | — | 2182.182 | 2780.252 | 3051.506 | — | 7480.961 | 5 | 0 | 0 | pass | True | False |
| L3-5 | ja-JP | — | 1760.929 | 2200.604 | 2414.585 | — | 5892.901 | 5 | 0 | 0 | fail | False | False |
| L3-6 | en-US | — | 1226.39 | — | — | — | 1245.413 | 1 | 0 | 0 | pass | — | False |
| L3-6 | ja-JP | — | 2037.418 | — | — | — | 2110.569 | 1 | 0 | 0 | pass | — | False |

State success 5/10 measured. Verifier rejected 0/5 state successes.

- confirmation_required

- decision_failed

- unsupported_background
