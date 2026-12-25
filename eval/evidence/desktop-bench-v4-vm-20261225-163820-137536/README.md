# hrns desktop text v4 · background · live · vm · 2026-12-25T07:39:28.028466+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 5f9584e769e1bcb25531ad840b5dd7502de84afd
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 8626.175 | 9086.677 | 9342.708 | — | 33499.527 | 5 | 0 | 0 | fail | — | False |
| L5-1 | ja-JP | — | 8275.703 | 8860.238 | 10024.621 | — | 18491.405 | 1 | 0 | 0 | fail | — | False |
| L5-2 | en-US | — | 6547.599 | 7188.596 | 7382.143 | — | 19109.692 | 4 | 0 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 5937.784 | 6346.339 | 6670.669 | 18591.169 | 19111.485 | 4 | 0 | 0 | pass | True | False |
| L5-3 | en-US | — | 2532.41 | 2979.592 | 3110.674 | 10797.254 | 10821.432 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 2049.364 | 2496.569 | 2625.576 | 13038.082 | 13088.327 | 4 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 1779.529 | 3416.888 | 3693.046 | 24849.05 | 24863.409 | 19 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 1942.762 | 4018.771 | 4402.592 | 27776.252 | 27821.437 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 3382.415 | 3877.882 | 7963.422 | — | 9962.12 | 3 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 2942.176 | 3270.201 | 3411.975 | — | 5563.581 | 2 | 0 | 0 | pass | True | False |

State success 8/8 measured. Verifier rejected 0/8 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_background
