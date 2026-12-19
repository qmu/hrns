# hrns desktop text v3 · background · live · vm · 2026-12-19T17:52:33.182647+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 29cd2bc73f4cb713d33ec9d05dfd87f83e146440
Binary SHA-256 `443fc5d3e15f37e85117e5fe9692193e3bca36ff5fddc1db3c42dc4419c1f0ee`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 15480.581 | — | — | — | 30514.13 | 3 | 4 | 0 | fail |
| L5-1 | ja-JP | — | 13668.872 | 18388.682 | 18565.313 | — | 87824.306 | 19 | 19 | 0 | fail |
| L5-2 | en-US | — | — | — | — | — | 1335.106 | 1 | 1 | 0 | fail |
| L5-2 | ja-JP | — | — | — | — | — | 1487.189 | 1 | 1 | 0 | fail |
| L5-3 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L5-3 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L5-4 | en-US | — | — | — | — | — | 820.288 | 1 | 0 | 0 | fail |
| L5-4 | ja-JP | — | — | — | — | — | 620.25 | 1 | 0 | 0 | fail |
| L5-5 | en-US | — | — | — | — | — | 7681.298 | 3 | 3 | 0 | fail |
| L5-5 | ja-JP | — | 13425.897 | 19080.649 | 19218.989 | — | 20860.589 | 4 | 5 | 0 | fail |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait

- actor_failed

- confirmation_required

- not_all_requests_checked

- stopped_before_draft
