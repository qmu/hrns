# hrns desktop text v3 · background · live · vm · 2026-12-21T15:32:18.032204+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision ad66688d203cab4c54e04e7c32ff7942fc1b5069
Binary SHA-256 `71cf244007bfa1fc93fb78c161c2963b049356d53eb21e3142c00d0065afc6f7`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 6689.642 | 8941.329 | 9115.938 | — | 27547.635 | 9 | 10 | 0 | fail |
| L5-1 | ja-JP | — | 5831.347 | 8826.599 | 9002.312 | — | 80792.186 | 24 | 25 | 0 | fail |
| L5-2 | en-US | — | 8361.571 | 12730.935 | 12914.902 | — | 32715.691 | 7 | 10 | 0 | fail |
| L5-2 | ja-JP | — | 7630.425 | 12481.145 | 12609.89 | — | 36036.485 | 7 | 10 | 0 | fail |
| L5-3 | en-US | — | 4736.518 | 9158.798 | 9286.432 | — | 37303.258 | 10 | 10 | 0 | fail |
| L5-3 | ja-JP | — | 4739.532 | 8014.033 | 8159.476 | — | 39440.319 | 10 | 10 | 0 | fail |
| L5-4 | en-US | — | 2142.362 | — | — | — | 5122.002 | 1 | 2 | 0 | fail |
| L5-4 | ja-JP | — | 2357.369 | — | — | — | 4921.719 | 1 | 2 | 0 | fail |
| L5-5 | en-US | — | 6392.352 | 10013.651 | 10150.221 | — | 30894.562 | 7 | 9 | 0 | pass |
| L5-5 | ja-JP | — | 7270.092 | 11173.801 | 11306.115 | — | 22654.32 | 6 | 7 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- blocked_external

- completion_unconfirmed

- confirmation_required

- decision_unavailable

- not_all_requests_checked

- overlay_draw_timeout
