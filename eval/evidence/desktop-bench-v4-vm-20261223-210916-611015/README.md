# hrns desktop text v4 · background · live · vm · 2026-12-23T12:09:47.762178+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision e6a8bb511923a630b5a7979f3a6b6845b6f7a8a7
Binary SHA-256 `e3e9d98ee3e9925943d63f437ebba27663844e4b8c54ebdca76058212eda2685`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 21222.338 | 21632.268 | 21802.698 | — | 60306.228 | 10 | 1 | 2 | pass | True | False |
| L5-1 | ja-JP | — | 14602.417 | 15026.263 | 15182.036 | — | 31557.134 | 4 | 0 | 1 | fail | False | False |
| L5-2 | en-US | — | 14046.693 | 14330.827 | 14477.263 | — | 46868.08 | 7 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 17432.987 | 17716.944 | 17866.636 | — | 49673.81 | 7 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 13573.911 | 14241.865 | 14419.381 | — | 36477.716 | 5 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 6175.572 | 6627.083 | 6766.846 | — | 35599.215 | 4 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 4004.725 | — | — | — | 14640.744 | 1 | 1 | 1 | fail | False | False |
| L5-4 | ja-JP | — | 3569.7 | — | — | — | 7739.176 | 1 | 1 | 1 | fail | False | False |
| L5-5 | en-US | — | — | — | — | — | 5771.988 | 2 | 0 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 13160.695 | 13491.711 | 13633.123 | — | 31258.721 | 6 | 1 | 1 | fail | False | False |

State success 5/10 measured. Verifier rejected 0/5 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- invalid_target

- mail_body_mismatched

- unsupported_background
