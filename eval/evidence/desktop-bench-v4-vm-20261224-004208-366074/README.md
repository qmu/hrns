# hrns desktop text v4 · background · live · vm · 2026-12-23T15:42:37.675441+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29b99df2c8cbac817e41ba84520030d708fef555
Binary SHA-256 `d60485c4d733483e5aed1348ffefc318546b38f42961bc7185c932650df7efaf`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 3414.96 | 7007.132 | 7405.06 | — | 30019.44 | 6 | 2 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 1826.772 | 6231.763 | 6645.874 | — | 32505.662 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 2822.975 | 3132.205 | 3270.81 | — | 34992.482 | 5 | 2 | 4 | pass | True | False |
| L4-2 | ja-JP | — | 4953.995 | 5260.117 | 5405.795 | — | 21461.107 | 3 | 1 | 2 | fail | False | False |
| L4-3 | en-US | — | 2863.774 | 4763.136 | 5038.827 | — | 23390.698 | 4 | 1 | 3 | pass | True | False |
| L4-3 | ja-JP | — | 1980.551 | 3900.339 | 4171.137 | — | 36333.865 | 4 | 1 | 3 | pass | True | False |
| L4-4 | en-US | — | 2322.392 | 5347.313 | 5590.815 | — | 11907.92 | 2 | 1 | 0 | fail | False | False |
| L4-4 | ja-JP | — | 2135.42 | 4999.891 | 5248.631 | — | 12464.247 | 2 | 1 | 0 | fail | False | False |
| L4-5 | en-US | — | — | — | — | 1507.979 | 1519.025 | 0 | 1 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 1809.624 | 1824.588 | 0 | 1 | 0 | pass | True | False |

State success 7/10 measured. Verifier rejected 0/7 state successes.

- unsupported_background
