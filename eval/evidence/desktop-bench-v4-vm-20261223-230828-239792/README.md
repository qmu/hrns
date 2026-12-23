# hrns desktop text v4 · background · offline · vm · 2026-12-23T14:08:55.120578+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 240a0d49c17b29fe2118bcc11b1f39f203c53b6d
Binary SHA-256 `fc776bdaa3e4d28c500ffa4a94fc799b990cd95646b341ae51d1e2da40b155cd`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1154.69 | 1286.892 | 1701.989 | — | 4085.669 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 585.018 | 660.536 | 1065.485 | — | 3371.634 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 633.172 | 647.627 | 799.695 | — | 5867.718 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 1044.848 | 1058.684 | 1195.732 | — | 6052.199 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 563.706 | 613.986 | 862.302 | — | 1366.019 | 2 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 482.481 | 523.972 | 768.648 | — | 1263.878 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 439.16 | 470.706 | 697.363 | — | 3354.37 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 468.945 | 503.668 | 731.759 | — | 3544.713 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 415.27 | 425.545 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 408.935 | 420.233 | 0 | 1 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.
