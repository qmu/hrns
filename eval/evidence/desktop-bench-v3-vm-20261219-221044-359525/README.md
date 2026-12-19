# hrns desktop text v3 · background · live · vm · 2026-12-19T13:13:29.953128+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 6e2c3f67eab89d164ca664f9ce5ef2e3ad5f9b24
Binary SHA-256 `73c322d042076fab36fa6dbb2adb071484792ff2de5fab8cf1f334a64b479559`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L4-1 | en-US | — | 4112.24 | — | — | — | 4155.313 | 1 | 0 | 0 | fail |
| L4-1 | ja-JP | — | 1185.743 | — | — | — | 1246.977 | 1 | 0 | 1 | fail |
| L4-2 | en-US | — | 4225.281 | 9121.516 | 9284.421 | — | 9750.579 | 1 | 2 | 0 | fail |
| L4-2 | ja-JP | — | 5968.444 | 10622.707 | 10751.737 | — | 33133.939 | 4 | 5 | 0 | fail |
| L4-3 | en-US | — | 727.723 | — | — | — | 741.032 | 1 | 0 | 0 | fail |
| L4-3 | ja-JP | — | 624.034 | — | — | — | 637.752 | 1 | 0 | 0 | fail |
| L4-4 | en-US | — | 3214.766 | 10984.442 | 11215.348 | — | 12205.635 | 3 | 2 | 0 | fail |
| L4-4 | ja-JP | — | 3248.05 | 14717.885 | 14944.781 | — | 15962.627 | 3 | 2 | 0 | fail |
| L4-5 | en-US | — | — | — | — | 9232.993 | 9243.297 | 0 | 1 | 0 | pass |
| L4-5 | ja-JP | — | — | — | — | 10086.282 | 10104.876 | 0 | 1 | 0 | pass |

- confirmation_required

- unsupported_background
