# hrns desktop text v4 · background · live · vm · 2026-12-25T08:37:08.477844+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision a505d9a09312e71992700290d88176f60fa03670
Binary SHA-256 `5129c7c5a4e0e59397ad2084d9d2a6e235d1e6744a86180e0ddc88b2f6bef7df`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 5533.384 | 5978.361 | 9994.125 | — | 30937.431 | 6 | 0 | 0 | fail | — | False |
| L5-1 | ja-JP | — | 7042.81 | 7513.931 | 7804.519 | — | 26328.573 | 5 | 0 | 0 | pass | True | False |
| L5-2 | en-US | — | 7905.804 | 8525.881 | 8842.711 | — | 25888.98 | 6 | 0 | 0 | pass | True | False |
| L5-2 | ja-JP | — | 5317.723 | 5647.46 | 6100.13 | — | 18558.448 | 4 | 0 | 0 | pass | True | False |
| L5-3 | en-US | — | 5472.24 | 5987.9 | 6408.856 | 19623.719 | 20016.433 | 5 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 6142.337 | 6633.33 | 6983.856 | 23978.795 | 24006.833 | 5 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | 3154.032 | 7041.838 | 7525.843 | 33747.908 | 33776.574 | 18 | 1 | 0 | pass | True | False |
| L5-4 | ja-JP | — | 2489.993 | 4695.921 | 5021.929 | 30211.619 | 30236.663 | 15 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 3108.129 | 3435.505 | 3577.116 | — | 6342.274 | 2 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3846.107 | 4285.304 | 4567.502 | — | 9854.499 | 3 | 0 | 0 | pass | True | False |

State success 9/9 measured. Verifier rejected 0/9 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- unsupported_background
