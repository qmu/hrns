# hrns desktop text v4 · background · live · vm · 2026-12-23T20:56:49.503135+00:00

L5 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision b27ae85e4c06cee718216ccfaf7cde55f76f94ba
Binary SHA-256 `83ef5313389db5e152009bc5b6a7e77cc994c44563ab1eb75045a834b2b9f00e`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L5-1 | en-US | — | 3281.262 | 3691.103 | 3871.532 | — | 10997.332 | 1 | 0 | 0 | fail | False | False |
| L5-1 | ja-JP | — | 2899.939 | 3323.048 | 3493.294 | — | 9903.876 | 1 | 0 | 0 | fail | False | False |
| L5-2 | en-US | — | 15955.013 | 16239.584 | 16386.383 | — | 29035.142 | 7 | 1 | 2 | pass | True | False |
| L5-2 | ja-JP | — | 41181.612 | 41466.827 | 41608.944 | — | 64506.643 | 12 | 1 | 3 | pass | True | False |
| L5-3 | en-US | — | 2720.431 | 3169.301 | 3319.518 | 15389.469 | 15442.142 | 4 | 0 | 0 | pass | True | False |
| L5-3 | ja-JP | — | 2601.714 | 3052.969 | 3204.152 | 15941.976 | 15971.912 | 4 | 0 | 0 | pass | True | False |
| L5-4 | en-US | — | — | — | — | — | — | — | — | — | fail | — | False |
| L5-4 | ja-JP | — | 1796.742 | 4068.953 | 4286.918 | 45636.997 | 45652.146 | 16 | 1 | 0 | pass | True | False |
| L5-5 | en-US | — | 4422.376 | 4751.495 | 4896.448 | — | 9241.903 | 3 | 0 | 0 | pass | True | False |
| L5-5 | ja-JP | — | 3286.626 | 3621.439 | 3777.97 | — | 8185.157 | 3 | 0 | 0 | pass | True | False |

State success 7/9 measured. Verifier rejected 0/7 state successes.

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- TimeoutError during text or fixture wait (L5-4 en-US) step 1 continue A ttfb_ms=1301 total_ms=1304 actor_gate ttfb_ms=1600 total_ms=1600 joint_review ttfb_ms=219 total_ms=220, step 2 continue A ttfb_ms=1150 total_ms=1156 joint_review ttfb_ms=158 total_ms=159, step 3 continue A ttfb_ms=2397 total_ms=2401 joint_review ttfb_ms=172 total_ms=172, step 4 continue A ttfb_ms=1099 total_ms=1103 joint_review ttfb_ms=159 total_ms=160, step 5 continue A ttfb_ms=1188 total_ms=1190 joint_review ttfb_ms=227 total_ms=229, step 6 continue A ttfb_ms=1489 total_ms=1492 joint_review ttfb_ms=169 total_ms=170, step 7 continue A ttfb_ms=1824 total_ms=1825 joint_review ttfb_ms=169 total_ms=169, step 8 continue A ttfb_ms=7106 total_ms=7108 joint_review ttfb_ms=145 total_ms=145, step 9 continue, step 10 continue A ttfb_ms=4884 total_ms=4887 joint_review ttfb_ms=154 total_ms=155, step 11 continue, step 12 continue A ttfb_ms=9605 total_ms=9610 joint_review ttfb_ms=164 total_ms=165, step 13 continue A ttfb_ms=14427 total_ms=14428, step 14 continue, step 15 continue A ttfb_ms=6703 total_ms=6707 joint_review ttfb_ms=228 total_ms=228, step 16 in_progress A ttfb_ms=14385 total_ms=14389 pending A_reask

- effect_not_observed
