# hrns desktop text v3 · background · live · vm · 2026-12-19T08:25:50.747057+00:00

L3 requires a frontmost Canary, unchanged pointer and pasteboard, no hrns session input and an inactive native target.

Apple M1 Ultra (Virtual) · macOS-27.3-arm64-arm-64bit-Mach-O · driver revision 924a04c94b8d92542cb85c71a6b3a97ced171398
Binary SHA-256 `1130ac472324b69c957a04705ccd4aa47c694af8277dfb72b48ff76b98115b47`

One cold trial per language and scenario, including skips and failures. Clocks start just before launching hrns with the original text. Speech and transcription are unmeasured.

Feedback marks the first target ring and label, pointer the completed glide, and answer the written reply. These are AppKit draw acknowledgements. Physical refresh and audible speech are unmeasured. Action marks the first successful AX dispatch or posted input (including the initial click for a drive edit). Done is the desktop loop return. Decisions include chat batches. Frames count images supplied to model calls. A dash means no measurement.

Live configured models, no injected delay.

| Scenario | Locale | Final | Feedback | Pointer | Action | Answer | Done | Decisions | Actor | Frames | Result |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| L3-1 | en-US | — | — | — | — | — | — | — | — | — | fail |
| L3-1 | ja-JP | — | — | — | — | — | — | — | — | — | fail |
| L3-2 | en-US | — | 5684.501 | 10277.233 | 10424.423 | — | 14978.9 | 2 | 3 | 0 | fail |
| L3-2 | ja-JP | — | 4592.256 | 9169.112 | 9298.764 | — | 13155.158 | 2 | 3 | 0 | fail |
| L3-3 | en-US | — | — | — | — | 6876.281 | 6893.522 | 0 | 1 | 1 | pass |
| L3-3 | ja-JP | — | — | — | — | 6490.257 | 6507.296 | 0 | 1 | 1 | pass |
| L3-4 | en-US | — | — | — | — | — | 12634.213 | 0 | 1 | 0 | fail |
| L3-4 | ja-JP | — | — | — | — | 5026.494 | 5040.106 | 0 | 1 | 1 | fail |
| L3-5 | en-US | — | 3975.122 | 8998.763 | 9139.047 | — | 30935.751 | 6 | 5 | 0 | fail |
| L3-5 | ja-JP | — | — | — | — | — | 1200.255 | 1 | 0 | 0 | fail |
| L3-6 | en-US | — | 1994.995 | — | — | — | 2014.156 | 1 | 0 | 0 | pass |
| L3-6 | ja-JP | — | — | — | — | — | 728.79 | 1 | 0 | 0 | fail |

- TimeoutError during text or fixture wait (L3-1 en-US) step 1 continue A ttfb_ms=347 total_ms=348 actor ttfb_ms=5512 total_ms=5513 actor_gate ttfb_ms=4885 total_ms=4886, step 2 continue A ttfb_ms=196 total_ms=197 B ttfb_ms=204 total_ms=204 actor ttfb_ms=4560 total_ms=4561 actor_gate ttfb_ms=3769 total_ms=3770, step 3 continue A ttfb_ms=156 total_ms=156 B ttfb_ms=505 total_ms=505 actor_gate ttfb_ms=3254 total_ms=3254, step 4 continue A ttfb_ms=187 total_ms=188 B ttfb_ms=468 total_ms=468 actor_gate ttfb_ms=2843 total_ms=2844, step 5 continue A ttfb_ms=192 total_ms=193 B ttfb_ms=306 total_ms=307 actor ttfb_ms=4151 total_ms=4152 actor_gate ttfb_ms=3588 total_ms=3588, step 6 continue A ttfb_ms=166 total_ms=167 B ttfb_ms=284 total_ms=285 actor ttfb_ms=4052 total_ms=4052 actor_gate ttfb_ms=2891 total_ms=2892, step 7 continue A ttfb_ms=161 total_ms=161 B ttfb_ms=767 total_ms=767 actor ttfb_ms=4209 total_ms=4210 actor_gate ttfb_ms=3039 total_ms=3040, step 8 continue A ttfb_ms=176 total_ms=177 B ttfb_ms=282 total_ms=283 actor ttfb_ms=3070 total_ms=3070 actor_gate ttfb_ms=3100 total_ms=3101, step 9 continue A ttfb_ms=171 total_ms=172 B ttfb_ms=281 total_ms=281 actor ttfb_ms=3762 total_ms=3762 actor_gate ttfb_ms=4632 total_ms=4633, step 10 in_progress A ttfb_ms=186 total_ms=187 actor ttfb_ms=7841 total_ms=7841 pending actor_gate

- TimeoutError during text or fixture wait (L3-1 ja-JP) step 1 continue A ttfb_ms=246 total_ms=246 actor ttfb_ms=6160 total_ms=6160 actor_gate ttfb_ms=6107 total_ms=6107, step 2 continue A ttfb_ms=192 total_ms=192 B ttfb_ms=416 total_ms=416 actor ttfb_ms=5570 total_ms=5571 actor_gate ttfb_ms=2266 total_ms=2267, step 3 continue A ttfb_ms=325 total_ms=325 B ttfb_ms=446 total_ms=447 actor_gate ttfb_ms=2480 total_ms=2480, step 4 continue A ttfb_ms=260 total_ms=260 B ttfb_ms=329 total_ms=330 actor ttfb_ms=4885 total_ms=4886 actor_gate ttfb_ms=3995 total_ms=3995, step 5 continue A ttfb_ms=170 total_ms=170 B ttfb_ms=480 total_ms=481 actor ttfb_ms=4695 total_ms=4696 actor_gate ttfb_ms=2895 total_ms=2895, step 6 continue A ttfb_ms=165 total_ms=165 B ttfb_ms=271 total_ms=272 actor ttfb_ms=2387 total_ms=2388 actor_gate ttfb_ms=2678 total_ms=2679, step 7 continue A ttfb_ms=207 total_ms=208 B ttfb_ms=279 total_ms=279 actor ttfb_ms=2827 total_ms=2828 actor_gate ttfb_ms=3218 total_ms=3218, step 8 continue A ttfb_ms=258 total_ms=259 B ttfb_ms=351 total_ms=351 actor ttfb_ms=3426 total_ms=3427 actor_gate ttfb_ms=2711 total_ms=2712, step 9 continue A ttfb_ms=331 total_ms=331 B ttfb_ms=193 total_ms=194 actor ttfb_ms=3622 total_ms=3623 actor_gate ttfb_ms=4850 total_ms=4850, step 10 in_progress A ttfb_ms=168 total_ms=168 actor ttfb_ms=3944 total_ms=3945 pending actor_gate

- actor_stopped

- confirmation_required

- native state or operation mismatch

- unsupported_background
