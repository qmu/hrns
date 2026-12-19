# hrns desktop text v3 · background · live · vm · 2026-12-19T13:08:21.141322+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6e2c3f67eab89d164ca664f9ce5ef2e3ad5f9b24
Binary SHA-256 `73c322d042076fab36fa6dbb2adb071484792ff2de5fab8cf1f334a64b479559`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 1560.172 | — | — | — | 1574.855 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 944.185 | — | — | — | 1016.639 | 1 | 0 | 1 | fail |
| L4-2 | en-US | — | 11561.873 | 26748.896 | 26873.473 | — | 45397.105 | 4 | 5 | 0 | fail |
| L4-2 | ja-JP | — | 4082.139 | 8613.45 | 8746.638 | — | 28238.014 | 4 | 5 | 0 | fail |
| L4-3 | en-US | — | 643.778 | — | — | — | 656.079 | 1 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 724.486 | — | — | — | 736.713 | 1 | 0 | 0 | fail |
| L4-4 | en-US | — | 3492.228 | — | — | — | 18564.007 | 1 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 3556.224 | — | — | — | 18599.087 | 1 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 5669.768 | 5691.853 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 5521.427 | 5540.221 | 0 | 1 | 0 | fail |

- confirmation_required

- native state or operation mismatch

- unsupported_background
