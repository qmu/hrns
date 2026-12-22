# hrns desktop text v4 · background + drive · offline · vm · 2026-12-22T16:33:03.098443+00:00

L7 uses one Canary. Background requires coexistence. Only the two guest canvas trials grant drive.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 9f075eda685acb6a3706ddca5d8955e738f6a22e
Binary SHA-256 `9db64a4872ffb27e8358258a28dec717efae5fdb373b94d0cd6a6eba8920b374`

One cold trial per language and scenario, including skips and failures. Time starts at process launch (orders and metrics) or first TUI text submission. L7-2 uses timed text, never speech. No transcription or published speed comparison.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Guest-only scripted replies. Instant pointer, no dwell. Plumbing only.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result | State success | Verifier rejected |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| L7-1 (background) | en-US | — | 1539.066 | 1547.75 | 1722.668 | — | 3797.622 | 6 | 1 | 2 | fail (confirmation_required) | False | False |
| L7-1 (background) | ja-JP | — | 1491.65 | 1494.019 | 1680.463 | — | 4146.194 | 6 | 1 | 2 | fail (confirmation_required) | False | False |
| L7-2 (background) | en-US | — | 1242.824 | 1276.229 | 1421.534 | — | 3864.599 | 4 | 0 | 2 | fail (unsupported_background) | — | False |
| L7-2 (background) | ja-JP | — | 742.226 | 765.307 | 932.848 | — | 3320.444 | 5 | 0 | 2 | fail (unsupported_background) | — | False |
| L7-3 (background) | en-US | — | 9301.919 | 9319.183 | 9611.068 | — | 10278.171 | 2 | 0 | 0 | pass | True | False |
| L7-3 (background) | ja-JP | — | 6305.68 | 6318.865 | 6593.943 | — | 7036.894 | 2 | 0 | 0 | pass | True | False |
| L7-4 (drive) | en-US | — | 628.182 | 682.894 | 897.686 | — | 4256.035 | 5 | 0 | 5 | pass | True | False |
| L7-4 (drive) | ja-JP | — | 862.242 | 932.849 | 1132.187 | — | 4890.406 | 5 | 0 | 5 | pass | True | False |
| L7-5 (drive) | en-US | — | 813.97 | 856.607 | 1050.234 | — | 5738.129 | 7 | 0 | 6 | pass | True | False |
| L7-5 (drive) | ja-JP | — | 1118.436 | 1229.853 | 1582.636 | — | 7852.428 | 7 | 0 | 6 | pass | True | False |

State success 6/8 measured. Verifier rejected 0/6 state successes.

Milliseconds. First and verified use the last clause as origin for L7-2. Verified is the first dispatch step ending with observed or reviewed effect. Step percentiles use nearest rank. Stop runs to desktop loop return, including classification.

| Task | Locale | First | Verified | Step p50 | Step p90 | End-to-end | After final text | Threshold | Stop |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L7-1 | en-US | 1722.668 | 2308.155 | 320.05 | 1080.192 | 3797.622 | — | — | — |
| L7-1 | ja-JP | 1680.463 | 2312.355 | 364.121 | 1229.783 | 4146.194 | — | — | — |
| L7-2 | en-US | — | — | 1102.277 | 1171.389 | 3864.599 | — | — | — |
| L7-2 | ja-JP | — | — | 357.902 | 1156.713 | 3320.444 | — | — | — |
| L7-3 | en-US | 9611.068 | 10239.512 | 1036.164 | 8791.47 | 10278.171 | — | 502.058 | — |
| L7-3 | ja-JP | 6593.943 | 7014.09 | 839.757 | 5668.391 | 7036.894 | — | 490.879 | — |
| L7-4 | en-US | 897.686 | 1826.415 | 1357.357 | 1461.076 | 4256.035 | — | — | — |
| L7-4 | ja-JP | 1132.187 | 2112.814 | 1474.157 | 1553.869 | 4890.406 | — | — | — |
| L7-5 | en-US | 1050.234 | 1581.699 | 859.242 | 1179.065 | 5738.129 | — | — | 83.103 |
| L7-5 | ja-JP | 1582.636 | 2404.852 | 1088.047 | 1822.518 | 7852.428 | — | — | 210.404 |

--list-tools: operate_desktop accepts target_app or target_apps (1-4)

- confirmation_required

- unsupported_background
