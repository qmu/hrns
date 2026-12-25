# hrns desktop text v4 · background · offline · vm · 2026-12-25T07:10:02.540756+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5f9584e769e1bcb25531ad840b5dd7502de84afd
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-1 | ja-JP | — | 1510.942 | 1557.405 | 2367.647 | — | 17357.659 | 15 | 1 | 1 | fail | — | False |
| L5-2 | en-US | — | 1846.829 | 1850.0 | 2088.807 | — | 5813.803 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1830.81 | 1833.476 | 2022.955 | — | 10229.657 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 781.017 | 788.906 | 987.564 | — | 4626.686 | 5 | 0 | 1 | fail | False | False |
| L5-3 | ja-JP | — | 1268.573 | 1288.909 | 1546.87 | — | 6068.848 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 1422.977 | 1509.95 | 1732.833 | — | 15948.971 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 1869.14 | — | — | — | 2327.129 | 1 | 0 | 1 | fail | False | False |
| L5-5 | en-US | — | 3326.201 | 3370.165 | 3653.691 | — | 7215.769 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 4302.217 | 4334.959 | 4725.53 | — | 8521.866 | 5 | 1 | 1 | pass | True | False |

State success 6/8 measured. Verifier rejected 0/6 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- unsupported_background
