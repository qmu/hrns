# hrns desktop text v4 · background · offline · vm · 2026-12-23T11:29:55.381858+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3f7e9c08e21b4e6694824173a0b12705750ce78a
Binary SHA-256 `ea54e27d9076b6632f9c58d01f48b65ed864349f0f114054913674ab20840717`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1055.282 | 1203.208 | 1625.512 | — | 4179.988 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 899.94 | 1042.499 | 1450.704 | — | 3873.849 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 1056.707 | 1075.284 | 1216.539 | — | 6857.2 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 1765.624 | 1843.374 | 2218.193 | — | 7969.31 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 636.27 | 702.939 | 1109.721 | — | 1625.335 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 626.74 | 703.688 | 1005.33 | — | 1534.157 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 1394.388 | 1573.01 | 2222.647 | — | 9312.143 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 724.984 | 901.486 | 1140.81 | — | 4404.111 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 565.83 | 577.862 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 497.601 | 509.297 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
