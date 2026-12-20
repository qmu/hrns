# hrns desktop text v3 · background · offline · vm · 2026-12-20T01:17:05.942394+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 4f9e044fd2450562b30f01b0c45822eefb0aadd7
Binary SHA-256 `0b7e1af7add09bb594a04800166963560f887c6527b9e27d368e2b7e69c5a88f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L5-1 | en-US | — | 956.702 | 967.105 | 1139.701 | — | 11931.12 | 24 | 1 | 0 | pass |
| L5-1 | ja-JP | — | 902.652 | 903.168 | 1058.951 | — | 10638.257 | 24 | 1 | 0 | pass |
| L5-2 | en-US | — | 1162.735 | 1164.786 | 1298.158 | — | 4356.775 | 8 | 1 | 0 | pass |
| L5-2 | ja-JP | — | 1219.433 | 1221.908 | 1370.386 | — | 4470.278 | 8 | 1 | 0 | pass |
| L5-3 | en-US | — | 649.643 | 656.48 | 796.606 | — | 4740.698 | 8 | 0 | 0 | pass |
| L5-3 | ja-JP | — | 596.91 | 604.516 | 736.608 | — | 4638.367 | 8 | 0 | 0 | pass |
| L5-4 | en-US | — | 505.83 | 515.638 | 658.828 | — | 7006.428 | 16 | 0 | 0 | pass |
| L5-4 | ja-JP | — | 471.511 | 483.92 | 624.791 | — | 6026.079 | 14 | 0 | 0 | pass |
| L5-5 | en-US | — | 691.943 | 692.295 | 819.85 | — | 2668.24 | 6 | 1 | 0 | pass |
| L5-5 | ja-JP | — | 709.164 | 716.423 | 844.032 | — | 2747.206 | 6 | 1 | 0 | pass |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
