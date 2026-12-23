# hrns desktop text v4 · background · live · vm · 2026-12-23T03:33:35.058370+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 72b71a7244b13605db0ce98425bdebfcdd509e59
Binary SHA-256 `cef71e1d86be9c4a637d4eb9d85da2df266184c2358b86321998911f34d17dfd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 58130.348 | 58577.822 | 58782.233 | — | 87766.081 | 10 | 0 | 2 | fail | False | False |
| L5-1 | ja-JP | — | 60406.205 | 60839.554 | 61022.802 | — | 87900.512 | 11 | 0 | 2 | fail | False | False |
| L5-2 | en-US | — | 16468.659 | 16756.519 | 16912.487 | — | 31456.833 | 5 | 1 | 2 | fail | True | True |
| L5-2 | ja-JP | — | 17222.077 | 17508.842 | 17648.299 | — | 51267.352 | 6 | 1 | 2 | fail | True | True |
| L5-3 | en-US | — | 8908.921 | 9357.286 | 9501.668 | — | 55521.361 | 5 | 1 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 11888.238 | 12340.263 | 12486.918 | — | 41702.322 | 4 | 1 | 1 | fail | True | True |
| L5-4 | en-US | — | 3318.39 | 8195.263 | 8342.244 | — | 25222.204 | 2 | 2 | 2 | fail | False | False |
| L5-4 | ja-JP | — | 4315.595 | 11259.179 | 11412.474 | — | 20708.34 | 2 | 2 | 2 | fail | False | False |
| L5-5 | en-US | — | 31008.431 | 31445.76 | 31652.893 | — | 47411.897 | 7 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 35309.898 | 35640.333 | 35794.88 | — | 60192.569 | 7 | 1 | 1 | pass | True | False |

State success 5/10 measured. Verifier rejected 4/5 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- mail_body_mismatched

- step_limit
