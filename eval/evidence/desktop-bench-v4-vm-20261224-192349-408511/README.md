# hrns desktop text v4 · background · live · vm · 2026-12-24T10:24:18.370600+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4adb56d24254196ccbcc48554b75b7c1e3e38279
Binary SHA-256 `c911496dc68b1c83fbaae37ed7b42f61f3adcab603e08b025a5c078dded12e60`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3831.343 | 4242.396 | 4416.117 | 19632.696 | 19663.098 | 5 | 0 | 0 | pass | True | False |
| L5-1 | ja-JP | — | 2836.186 | 3259.667 | 3427.496 | 16566.166 | 16604.459 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 29104.219 | 29389.883 | 29547.488 | — | 56873.338 | 9 | 1 | 3 | fail | True | False |
| L5-2 | ja-JP | — | 22188.929 | 22474.361 | 22634.863 | — | 31276.317 | 5 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 3068.74 | 3517.04 | 3664.486 | 12018.579 | 12088.38 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 3153.573 | 3603.315 | 3753.097 | 13110.55 | 13143.204 | 4 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 2099.872 | 4581.427 | 4805.385 | 27368.677 | 27387.772 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2267.868 | 4059.217 | 4286.222 | 23805.931 | 23819.959 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 3726.508 | 4059.117 | 4210.231 | — | 7161.855 | 3 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3144.504 | 3472.721 | 3622.384 | — | 6742.052 | 3 | 0 | 0 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- decision_failed
