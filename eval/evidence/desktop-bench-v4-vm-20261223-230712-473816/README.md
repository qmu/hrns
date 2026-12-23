# hrns desktop text v4 · background · offline · vm · 2026-12-23T14:07:39.150641+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `70c645a89014276596712dc8bf31451aef3a1bae1ecf0bde326c4345e09da0ab`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2513.452 | 2632.312 | 3049.811 | — | 5583.161 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 472.98 | 532.318 | 949.072 | — | 3286.519 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 638.871 | 652.35 | 789.658 | — | 5781.953 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 977.521 | 999.86 | 1144.587 | — | 6088.43 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 536.743 | 598.525 | 843.244 | — | 1363.706 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 511.669 | 546.448 | 793.471 | — | 1272.475 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 482.193 | 526.823 | 752.071 | — | 3508.737 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 423.98 | 459.094 | 685.584 | — | 3396.738 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 436.039 | 448.385 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 429.391 | 439.074 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
