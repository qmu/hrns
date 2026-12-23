# hrns desktop text v4 · background · offline · vm · 2026-12-23T21:49:04.623359+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 17d8f65ade79ebdcc0ab26c27ccd18bb5ba25572
Binary SHA-256 `379b3637d0cc9f154f9487c737621455fcdf718e0f2d81852813daafa4ff331f`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted L5 replies. Instant pointer, no dwell. No model quality claim.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 1157.588 | 1176.187 | 1357.081 | — | 11519.53 | 15 | 1 | 1 | pass | True | False |
| L5-1 | ja-JP | — | 1518.174 | 1524.437 | 1707.166 | — | 11624.914 | 15 | 1 | 1 | pass | True | False |
| L5-2 | en-US | — | 1363.742 | 1365.961 | 1513.96 | — | 4802.037 | 8 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 1227.395 | 1227.944 | 1421.134 | — | 4732.759 | 8 | 1 | 2 | pass | True | False |
| L5-3 | en-US | — | 693.52 | 701.802 | 840.337 | — | 4746.078 | 7 | 1 | 1 | pass | True | False |
| L5-3 | ja-JP | — | 683.841 | 692.002 | 846.466 | — | 4721.583 | 7 | 1 | 1 | pass | True | False |
| L5-4 | en-US | — | 496.457 | 531.691 | 671.871 | — | 7191.296 | 9 | 8 | 8 | pass | True | False |
| L5-4 | ja-JP | — | 476.615 | 507.631 | 656.362 | — | 6144.437 | 8 | 7 | 7 | pass | True | False |
| L5-5 | en-US | — | 828.596 | 837.78 | 976.063 | — | 2473.394 | 5 | 1 | 1 | pass | True | False |
| L5-5 | ja-JP | — | 776.978 | 777.531 | 921.809 | — | 2458.257 | 5 | 1 | 1 | pass | True | False |

State success 10/10 measured. Verifier rejected 0/10 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)
