# hrns desktop text v4 · background · offline · vm · 2026-12-25T07:15:20.791744+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5f9584e769e1bcb25531ad840b5dd7502de84afd
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-1 | ja-JP | — | 5941.353 | 5962.395 | 6291.018 | — | 30092.365 | 16 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 2668.732 | 2672.518 | 2895.08 | — | 11576.21 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 4258.621 | 4262.337 | 4774.948 | — | 13916.7 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 3220.69 | 3270.383 | 3580.258 | — | 11419.381 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 2431.871 | 2463.964 | 3241.199 | — | 14304.365 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 2169.604 | 2381.544 | 5051.95 | — | 19708.925 | 10 | 9 | 9 | pass | True | False |
| L5-4 | ja-JP | — | 2552.586 | 2632.587 | 2908.224 | — | 14721.511 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 4477.021 | 4504.393 | 5106.376 | — | 8454.838 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 2335.021 | 2361.588 | 2553.814 | — | 5173.996 | 5 | 1 | 1 | pass | True | False |

State success 9/9 measured. Verifier rejected 0/9 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_background
