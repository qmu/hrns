# hrns desktop text v4 · background · live · vm · 2026-12-25T14:55:41.976966+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 1bf990af555dc7aadc6537ebcafda4c3c7f964a1
Binary SHA-256 `746a01b65da414f3232663d04accb551d8d4e4c38d13329331fb277f87b60435`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-1 | ja-JP | — | 4649.759 | 5541.334 | 5936.119 | — | 27084.34 | 6 | 0 | 0 | fail | — | False |
| L5-2 | en-US | — | 6735.918 | 7076.194 | 7239.516 | — | 18811.34 | 4 | 0 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 5976.763 | 6338.452 | 6553.441 | — | 16708.318 | 4 | 0 | 0 | pass | True | False |
| L5-3 | en-US | — | 6551.871 | 7031.474 | 7270.778 | — | 20746.622 | 5 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 6175.212 | 6626.792 | 7244.375 | — | 55779.023 | 10 | 0 | 0 | fail | True | True |
| L5-4 | en-US | — | 2548.193 | 4581.83 | 5010.649 | 34888.914 | 34978.283 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 4087.908 | 6567.369 | 7024.433 | 37717.191 | 37741.208 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 5743.14 | 6128.051 | 6294.366 | — | 11592.23 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 7544.046 | 7932.555 | 8215.945 | — | 11683.816 | 2 | 0 | 0 | pass | True | False |

State success 8/8 measured. Verifier rejected 1/8 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- unsupported_background
