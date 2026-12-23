# hrns desktop text v4 · background · live · vm · 2026-12-23T06:41:08.167367+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision d5c2a2c47ee281db33ab40b0ed460e9604e02a69
Binary SHA-256 `3d55c1c463ba777f69af2c6e90968bc2e069385fa989b7a474a628e60956486e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 61194.576 | 61735.836 | 61911.372 | — | 86034.739 | 11 | 0 | 2 | fail | False | False |
| L5-1 | ja-JP | — | — | — | — | — | 51198.316 | 6 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 15708.986 | 15993.18 | 16138.273 | — | 27977.809 | 7 | 1 | 3 | pass | True | False |
| L5-2 | ja-JP | — | 14830.335 | 15116.859 | 15298.374 | — | 26982.86 | 5 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 14717.96 | 15168.973 | 15305.824 | — | 35208.092 | 5 | 1 | 2 | pass | True | False |
| L5-3 | ja-JP | — | 7742.734 | 8191.447 | 8348.107 | — | 33889.545 | 6 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 3237.192 | 6690.205 | 6843.063 | — | 17329.234 | 2 | 2 | 2 | fail | False | False |
| L5-4 | ja-JP | — | 2125.335 | — | — | — | 8824.127 | 1 | 1 | 1 | fail | False | False |
| L5-5 | en-US | — | 9718.634 | 10049.988 | 10197.184 | — | 21687.94 | 5 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 29722.973 | 30126.028 | 30291.18 | — | 47840.436 | 6 | 1 | 1 | fail | False | False |

State success 4/10 measured. Verifier rejected 0/4 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- decision_failed

- mail_body_mismatched

- step_limit
