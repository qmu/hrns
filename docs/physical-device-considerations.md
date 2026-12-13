# Physical devices: what hrns must handle

Status: design notes from 2026-11-05, nothing built. Device design lives in the `physical` repository
(`projects/004-handheld-vision`). This file lists only what hrns itself must change or decide.

## Shape

A device runs no agent loop. The parent (Standard or Full) keeps the loop, model calls, context and credentials. The device
exposes tools and enforces its own limits. A Raspberry Pi Zero 2 W can run ordinary Linux hrns code; a microcontroller
("nano") needs a separate `no_std` implementation.

## Gaps found in the code

- **Images in model input:** no provider path sends images today. A search of `src` and `lua` finds only container-image
  uses. Vision needs image content in tool results.
- **Claude command route:** `src/control/anthropic.rs` sends the transcript to `claude -p` as text. Whether this route can carry
  images is unverified; it may need another input format, or images may work only on the ChatGPT route.

## To design

- **Image budget:** size and token limits per image, downscaling at the parent, and counting images in the existing budgets.
- **Compaction and sessions:** an old image must not be resent every turn. Decide when it becomes a text summary plus a file
  reference, and where image files are stored.
- **Evidence:** a result may cite a photo as evidence for a claim. Keep the file, time and tool call together. A photo supports
  what it shows; it does not by itself prove a task complete.
- **Remote tool protocol:** the parent to device link. The device declares tools and limits at connection, and each call carries
  a sequence number so a reconnect cannot run it twice.
- **Unknown outcomes:** a lost reply stays `unknown`, as with exec today, and is never replayed blindly. Long actions carry a
  lease that stops the device if not renewed.
- **Authority:** the parent may narrow what a device declares, never widen it. Device credentials are per device and separate
  from model credentials.
- **Sleep and latency:** a battery device may be asleep or gone. Timeouts and messages must separate "asleep", "disconnected"
  and "failed".
- **Structured refusals:** "stopped at the force limit" and "stopped by a person" must reach the model as distinct results, so it
  can choose the next step.
- **Human input:** a physical button may approve a step, and speech may ask for one. Both are ordinary tools. Sound and lights
  are options the owner sets; hrns does not force them. Fixed device limits are for machine safety, such as arm torque.

## Related bug fixed

A prompt sent right after TUI launch failed because the startup `--list-commands` process held the workspace lock
(`3ea963a8`). That process should not need the lock at all; the fix only waits for it. A device or service calling
`--list-commands` beside a running hrns can still collide, so removing the lock there remains open.
