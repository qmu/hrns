# hrns desktop text v4 · background · offline · vm · 2026-12-22T16:30:02.762520+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision c316acd4a1a01ad1c309fff71ae24a251692b5b9
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 1519.692 | 1704.275 | — | — | 2284.096 | 1 | 0 | 0 | fail | False | False |
| L4-1 | ja-JP | — | 682.957 | 698.279 | 1163.722 | — | 4498.647 | 6 | 0 | 6 | pass | True | False |
| L4-2 | en-US | — | 899.746 | 915.401 | 1058.004 | — | 3242.032 | 3 | 0 | 3 | fail | — | False |
| L4-2 | ja-JP | — | 725.806 | 740.281 | 895.478 | — | 2814.446 | 3 | 0 | 3 | fail | — | False |
| L4-3 | en-US | — | 768.118 | 782.949 | 1061.004 | — | 1762.007 | 2 | 0 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 1323.168 | 1338.38 | 1611.719 | — | 2512.73 | 3 | 0 | 2 | pass | True | False |
| L4-4 | en-US | — | 1480.814 | 1492.885 | 1721.785 | — | 5759.34 | 5 | 0 | 2 | pass | True | False |

State success 4/5 measured. Verifier rejected 0/4 state successes.

- unsupported_background
