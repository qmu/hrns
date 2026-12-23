# hrns desktop text v4 · background · live · vm · 2026-12-23T02:50:46.988737+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 196b8dd04a4c7ba14cc46b40706f3b3868f279f4
Binary SHA-256 `f101091bad9c6ffff800f1e2b7ee965a733cddb76638c027aac9757a0d016684`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 4404.826 | 6961.399 | 7352.015 | — | 11259.87 | 2 | 1 | 0 | fail | False | False |
| L4-1 | ja-JP | — | — | — | — | — | 3836.024 | 1 | 0 | 1 | fail | False | False |
| L4-2 | en-US | — | 6308.653 | 6620.538 | 6753.167 | — | 14685.313 | 2 | 1 | 1 | fail | False | False |
| L4-2 | ja-JP | — | 5765.647 | 6068.689 | 6202.162 | — | 39972.591 | 4 | 2 | 2 | fail | True | False |
| L4-3 | en-US | — | 4168.399 | 6133.577 | 6385.94 | — | 24139.796 | 2 | 1 | 1 | fail | True | False |
| L4-3 | ja-JP | — | 1786.543 | 3974.559 | 4233.458 | — | 22138.202 | 2 | 1 | 1 | fail | True | False |
| L4-4 | en-US | — | 4245.86 | 9428.65 | 9667.015 | — | 20954.686 | 3 | 2 | 2 | fail | True | False |
| L4-4 | ja-JP | — | 3182.121 | 5349.288 | 5587.358 | — | 35624.51 | 4 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 2296.373 | 2307.88 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | — | 1880.553 | 0 | 1 | 0 | fail | False | False |

State success 6/10 measured. Verifier rejected 0/6 state successes.

- decision_failed

- invalid_actor_command
