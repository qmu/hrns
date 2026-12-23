# hrns desktop text v4 · background · live · vm · 2026-12-23T02:36:34.487085+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 196b8dd04a4c7ba14cc46b40706f3b3868f279f4
Binary SHA-256 `f101091bad9c6ffff800f1e2b7ee965a733cddb76638c027aac9757a0d016684`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | 49794.613 | 6 | 0 | 2 | fail | False | False |
| L5-1 | ja-JP | — | 31813.222 | 32606.645 | 32784.594 | — | 79029.813 | 9 | 1 | 2 | fail | True | False |
| L5-2 | en-US | — | — | — | — | — | 29977.66 | 5 | 0 | 3 | fail | False | False |
| L5-2 | ja-JP | — | — | — | — | — | 32935.943 | 4 | 0 | 3 | fail | False | False |
| L5-3 | en-US | — | 7792.528 | 8244.72 | 8380.642 | — | 33905.685 | 4 | 1 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 7622.049 | 8077.271 | 8206.458 | — | 33440.687 | 4 | 1 | 1 | fail | True | True |
| L5-4 | en-US | — | 4567.305 | 11905.319 | 12074.518 | — | 22657.503 | 2 | 2 | 2 | fail | False | False |
| L5-4 | ja-JP | — | 2897.447 | — | — | — | 6911.612 | 1 | 1 | 1 | fail | False | False |
| L5-5 | en-US | — | 19226.371 | 19556.616 | 19697.848 | — | 29642.429 | 5 | 1 | 1 | fail | False | False |
| L5-5 | ja-JP | — | 14840.021 | 15170.634 | 15310.844 | — | 36341.91 | 6 | 1 | 1 | fail | False | False |

State success 3/10 measured. Verifier rejected 2/3 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed

- confirmation_required

- decision_failed

- decision_unavailable

- mail_body_mismatched
