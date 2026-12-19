# hrns desktop text v3 · background + drive · offline · vm · 2026-12-19T23:04:48.874226+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 8fb13dcec4f1be9406e39e0c0b02d6da1b61c287
Binary SHA-256 `a950830d2fd7912a66e1c601d63ec5e6cc7bc1da4e4514e26f8351f165feb4d9`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L7-1 (background) | en-US | — | 1427.726 | 1435.294 | 2157.8 | — | 10063.036 | 20 | 0 | 0 | pass |
| L7-1 (background) | ja-JP | — | 1548.865 | 1549.39 | 1698.8 | — | 9039.688 | 20 | 0 | 0 | pass |
| L7-2 (background) | en-US | — | 539.152 | 551.27 | 693.056 | 10312.064 | 10329.853 | 16 | 1 | 0 | pass |
| L7-2 (background) | ja-JP | — | 451.81 | 466.221 | 602.784 | 10250.143 | 10261.668 | 16 | 1 | 0 | pass |
| L7-3 (background) | en-US | — | 9370.524 | 9379.828 | 9602.267 | — | 10376.04 | 10 | 0 | 0 | pass |
| L7-3 (background) | ja-JP | — | 6093.616 | 6102.132 | 6324.243 | — | 6804.188 | 7 | 0 | 0 | pass |
| L7-4 (drive) | en-US | — | 487.214 | 529.823 | 691.573 | — | 3400.522 | 21 | 0 | 21 | fail (outside_or_unobserved_canvas_input) |
| L7-4 (drive) | ja-JP | — | 474.851 | 510.009 | 671.179 | — | 3247.568 | 21 | 0 | 21 | fail (outside_or_unobserved_canvas_input) |
| L7-5 (drive) | en-US | — | 541.32 | 569.91 | 717.208 | — | 5393.718 | 12 | 0 | 14 | pass |
| L7-5 (drive) | ja-JP | — | 533.568 | 570.432 | 716.019 | — | 5279.678 | 12 | 0 | 13 | pass |

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 2157.8 | 2745.905 | 882.624 | 947.982 | 10063.036 | — | — | — |
| L7-1 | ja-JP | 1698.8 | 2262.299 | 830.991 | 902.452 | 9039.688 | — | — | — |
| L7-2 | en-US | -9347.784 | -8660.698 | 1040.578 | 1131.189 | 10329.853 | 289.013 | — | — |
| L7-2 | ja-JP | -9406.622 | -8872.621 | 887.214 | 1126.739 | 10261.668 | 252.262 | — | — |
| L7-3 | en-US | 9602.267 | 10366.412 | 1091.711 | 1175.333 | 10376.04 | — | 480.168 | — |
| L7-3 | ja-JP | 6324.243 | 6793.136 | 1094.164 | 1158.524 | 6804.188 | — | 219.897 | — |
| L7-4 | en-US | 691.573 | 1381.075 | 92.456 | 97.29 | 3400.522 | — | — | — |
| L7-4 | ja-JP | 671.179 | 1200.373 | 94.33 | 98.783 | 3247.568 | — | — | — |
| L7-5 | en-US | 717.208 | 1416.143 | 923.559 | 1077.428 | 5393.718 | — | — | 56.016 |
| L7-5 | ja-JP | 716.019 | 1408.165 | 787.733 | 1075.191 | 5279.678 | — | — | 61.456 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- outside_or_unobserved_canvas_input
