# hrns desktop text v4 · background · live · vm · 2026-12-23T16:49:56.037553+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 3177598fa825ddc4eef7789aa91145e7e1d69f42
Binary SHA-256 `80ff9e8bd9dc6d7dd7d44609b39e5b2dfab2007c2052d37d014f29a381509759`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3559.28 | 6683.899 | 7077.376 | — | 24311.778 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 2477.603 | 5547.93 | 5938.818 | — | 25869.588 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 4529.924 | 4839.974 | 4974.539 | — | 47296.34 | 6 | 2 | 5 | pass | True | False |
| L4-2 | ja-JP | — | 4104.01 | 4409.545 | 4537.883 | — | 26755.569 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 3637.948 | 5763.382 | 6028.897 | — | 33910.788 | 5 | 1 | 2 | pass | True | False |
| L4-3 | ja-JP | — | 3106.985 | 4668.392 | 4949.778 | — | 33587.707 | 4 | 1 | 2 | pass | True | False |
| L4-4 | en-US | — | 1839.387 | 5794.571 | 6031.762 | — | 12901.05 | 3 | 1 | 0 | fail | False | False |
| L4-4 | ja-JP | — | 2228.746 | 4075.182 | 4302.785 | — | 26560.541 | 4 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 1641.234 | 1652.305 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 3200.707 | 3213.302 | 0 | 2 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
