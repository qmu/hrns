# hrns desktop text v4 · background · live · vm · 2026-12-22T17:51:00.657911+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 999310d927f1d8c4b687d42f88ca72c79fb6e6a2
Binary SHA-256 `d16fadcc8235f21a8dc104dc4ba77cde8aefec8646cc9037c522a7c89ef1bbf7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 9126.148 | 9794.149 | 9968.121 | — | 27537.237 | 9 | 0 | 2 | pass | True | False |
| L5-1 | ja-JP | — | 10483.237 | 10907.984 | 11077.321 | — | 28806.81 | 9 | 0 | 2 | pass | True | False |
| L5-2 | en-US | — | 7080.872 | 7365.14 | 7509.965 | — | 12015.885 | 5 | 0 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 6832.71 | 7119.621 | 7264.708 | — | 11766.845 | 5 | 0 | 2 | pass | True | False |
| L5-3 | en-US | — | 3205.164 | 3656.731 | 3793.945 | — | 11164.15 | 4 | 0 | 1 | fail | True | True |
| L5-3 | ja-JP | — | 3281.451 | 3733.482 | 3871.209 | — | 11253.28 | 4 | 0 | 1 | fail | True | True |
| L5-4 | en-US | — | 2226.043 | 2512.812 | 2686.903 | — | 25193.935 | 10 | 0 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 1754.452 | 2039.438 | 2180.387 | — | 20759.01 | 9 | 0 | 8 | pass | True | False |
| L5-5 | en-US | — | 6531.59 | 6859.5 | 6995.717 | — | 13251.327 | 6 | 0 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 5191.593 | 5519.428 | 5656.351 | — | 14284.425 | 6 | 0 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 2/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- completion_unconfirmed
