# hrns desktop text v4 · background · live · vm · 2026-12-23T02:12:16.642349+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6bb5f151ef77c349d5cfa596304a1a2e284a005f
Binary SHA-256 `2c2d1ee16369c0ebc47ebf4dddb707d27537c20e64a62f497e663696f0eb356c`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | — | — | — | — | 3219.751 | 1 | 0 | 1 | fail | False | False |
| L5-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-2 | en-US | — | — | — | — | — | 3370.362 | 1 | 0 | 1 | fail | False | False |

State success 0/2 measured. Verifier rejected 0/0 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_unavailable

- unsupported_background
