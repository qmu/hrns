# hrns desktop text v4 · background · offline · vm · 2026-12-23T21:53:28.303744+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell for interactive tasks. Search verification waits for rendered results. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 761.925 | 875.664 | 1309.069 | — | 3843.555 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 701.319 | 820.122 | 1223.94 | — | 3685.744 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 634.839 | 653.097 | 836.925 | — | 1737.821 | 1 | 0 | 1 | fail | False | False |
| L4-2 | ja-JP | — | 524.067 | 540.319 | 667.846 | — | 5858.107 | 5 | 2 | 4 | pass | True | False |
| L4-3 | en-US | — | 1241.671 | 1363.163 | 1614.015 | — | 2203.636 | 3 | 1 | 1 | pass | True | False |
| L4-3 | ja-JP | — | 538.555 | 623.8 | 887.516 | — | 1396.871 | 2 | 1 | 1 | pass | True | False |
| L4-4 | en-US | — | 482.294 | 565.261 | 799.162 | — | 3523.807 | 5 | 3 | 2 | pass | True | False |
| L4-4 | ja-JP | — | 487.891 | 553.682 | 786.224 | — | 3543.655 | 5 | 3 | 2 | pass | True | False |
| L4-5 | en-US | — | — | — | — | 500.376 | 515.728 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 473.17 | 483.963 | 0 | 1 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
