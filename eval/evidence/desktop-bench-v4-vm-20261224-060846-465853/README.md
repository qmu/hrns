# hrns desktop text v4 · background · live · vm · 2026-12-23T21:09:15.387073+00:00

L4 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L4-1 | en-US | — | 2324.229 | 2722.46 | 3122.779 | 13134.018 | 13197.553 | 6 | 0 | 0 | pass | True | False |
| L4-1 | ja-JP | — | 3029.926 | 6015.496 | 6405.955 | — | 29782.175 | 6 | 2 | 6 | pass | True | False |
| L4-2 | en-US | — | 2000.595 | 2313.409 | 2446.998 | 11154.466 | 11178.828 | 6 | 0 | 0 | pass | True | False |
| L4-2 | ja-JP | — | 1743.33 | 2047.801 | 2191.339 | 11422.713 | 11442.41 | 7 | 0 | 0 | pass | True | False |
| L4-3 | en-US | — | 1829.262 | 2297.025 | 2539.89 | 5892.584 | 5907.708 | 3 | 0 | 0 | pass | True | False |
| L4-3 | ja-JP | — | 1970.793 | 2435.387 | 4334.701 | 8413.537 | 8433.918 | 4 | 0 | 0 | pass | True | False |
| L4-4 | en-US | — | 1662.398 | 2085.862 | 2324.029 | 9238.266 | 9252.427 | 4 | 0 | 0 | pass | True | False |
| L4-4 | ja-JP | — | 1575.025 | 1981.752 | 2230.449 | — | 4728.219 | 2 | 0 | 0 | fail | False | False |
| L4-5 | en-US | — | — | — | — | 3588.599 | 3601.651 | 0 | 2 | 0 | pass | True | False |
| L4-5 | ja-JP | — | — | — | — | 3410.495 | 3429.279 | 0 | 2 | 0 | pass | True | False |

State success 9/10 measured. Verifier rejected 0/9 state successes.

- unsupported_background
