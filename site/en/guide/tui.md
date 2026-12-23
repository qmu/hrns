# Terminal interface

Start Full in an interactive terminal with `hrns --root /path/to/project` to open a new conversation. Type an instruction and press Enter. The display near the input shows the active tool or elapsed wait. After a reply, send another message in the same input to continue.

## Enter and interrupt a task

| Action | Input |
| --- | --- |
| Insert a newline | Ctrl+J |
| Steer a running task | Type the additional instruction and press Enter |
| Stop the current run | Esc |
| Recall earlier input | Up/Down or Ctrl+P/Ctrl+N |
| Edit a long prompt | Ctrl+G opens the editor selected by `VISUAL` or `EDITOR` |
| Complete a file path | Type `@` and part of the path, then press Tab to insert the path |
| Exit | `/quit` or `exit` |

## Open conversations and results

Type `/` to see command suggestions. Keep typing to filter them, use the arrow keys to select one and press Enter to run it.

| Command | Purpose |
| --- | --- |
| `/help` | List the commands available in this session. |
| `/new`, `/resume` | Start a new conversation or choose a saved one. |
| `/tools` | Open the tool history. Select an entry and press Enter to read its result. |
| `/status` | Inspect usage, remaining budgets and queue status. |
| `/model`, `/accounts` | Change the model, reasoning effort or connection. |
| `/compact` | Summarize the conversation to free context for the next instruction. |
| `/skills [PAGE]` | Open the [Agent Skills](../extend/skills) list and diagnostics. |
| `/skill NAME [REQUEST]` | Activate a skill. Complete its name after typing `/skill `. |

Use `hrns --root . --session review` to start with a name. Use `hrns --root . --continue` in the same workspace to reopen the last conversation.

## Customize the status line

The status line shows the model, workspace and remaining context. To choose which fields appear, save a Lua function like this in `~/.config/hrns/statusline.lua` and restart the TUI.

```lua
return function(s)
  return s.model .. " | " .. s.session .. " | " .. s.access
end
```

## Use optional features

See [Queue and daemon](../ops/queue-daemon) to submit work to a queue. To explore saved summaries and original passages, open `/memory` in a session with `recoverable_compaction` enabled.

### Assign design, implementation and review

For a Full parent session, store the Anthropic and Gemini API keys and sign in to your local Codex CLI. Prepare a configuration file selecting a model for each role. See [Configuration](../reference/config).

```sh
hrns control login-anthropic
hrns control login-gemini
hrns --config roles.json --model claude-fable-5-2 --extensions +orchestrate --access full
```

Choose the Anthropic connection in `/accounts` and enter `/orchestrate GOAL`. The parent sends selected files to Gemini for design, reviews the design and delegates edits to Codex. After inspecting the changes and running checks, it requests a separate read-only review. To get a second opinion without delegating edits, see `/consult` in [Subagents and parallel work](./subagents).

### Analyse, review and implement in parallel as a team

`+orchestrate` also adds the `team` tool and the `/team` command. The parent model (for example `claude-opus-5-5`) leads and hands work to the configured members at once. Without `team` in the configuration, the default team is used:

```json
{"team": [
  {"name": "planner", "role": "plan", "harness": "gemini", "model": "gemini-4-carbon"},
  {"name": "reviewer", "role": "review", "harness": "claude", "model": "claude-fable-5-2"},
  {"name": "implementer", "role": "implement", "harness": "codex", "model": "gpt-6.2-sol", "effort": "low", "service_tier": "fast"}
]}
```

- A reviewer ends with `VERDICT: PASS` or `VERDICT: FAIL`, which is read as its verdict. Only `codex` and `antigravity` members can edit.
- Up to eight members and eight tasks per `team` call. Give parallel implementers disjoint `paths`; changes outside them are reported as `changed_outside_owned_paths`.

```sh
hrns --model claude-opus-5-5 --extensions +orchestrate --access full
```

Enter `/team GOAL` to plan, review, implement in parallel, inspect and run a final review. In the terminal, running members appear one per line above the composer with status, elapsed time and newest output line; each leaves one result line when done (Ctrl+O opens the answer). In the Web UI, press カラムで並べる on the team board to lay out one column per member.

### Operate a browser using screenshots

Register the permitted HTTPS origins in `secret_broker`. Configure an installed Chromium image and its executable in `docker.browser`. Use `hrns control login-openai` to store an OpenAI API key for computer requests. A ChatGPT sign-in route is also available, subject to provider access.

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +computer_use
```

Ask the parent to use `operate_browser` with the configured action and start URL. The goal and screenshots are sent to OpenAI. Use the [web interface](../ops/web) to compare the reported answer with saved screenshots. For origin, image and login-step examples, see [Browser configuration](https://github.com/qmu/hrns/blob/main/docs/native-browser.md#computer-use).

### Preview a macOS app action

On macOS 14.2 or later, hrns requests missing Accessibility and Screen Recording permissions once each per process and stops the operation. Only an interactive TUI opens the matching System Settings panes. macOS itself may prompt even with `-p`.

Check the app named by hrns against System Settings, grant access and retry. macOS may attribute access to Terminal or tmux, which can extend the grant to other programs it launches. For a separate hrns entry, start hrns directly from a launchd agent in your logged-in GUI session.

By default, without a Clef-2 grant, the session chat model handles decisions. Choose a vision-capable model. No Cloudflare key is needed. See [configuration and budgets](https://github.com/qmu/hrns/blob/main/docs/desktop-use.md).

To use TypeSafe Jev, store your key with `hrns control login-openrouter`. In the parent config, set `"desktop_decider":"jev"`, grant `{"jev":"openrouter"}` in `elastic.decision.models` and set a positive `elastic.decision.max_calls` limit. OpenRouter receives the questions and any window images needed for the decision.

For [VM trials with Clef-2 or Jev](https://github.com/qmu/hrns/blob/main/docs/desktop-use.md#vm-text-benchmark), sign in on the host. The driver sets the guest's `decision_base_url` and the host proxy adds credentials. Keep keys and account IDs out of the config file.

```sh
hrns --preset full --access full --config /operator/hrns.json --extensions +desktop_use
```

To watch the current window in the [Web UI locally or on an opted-in tailnet](../ops/web), enable `"desktop_live_view": true` in both configurations and start Web first in the same workspace. Grant Input Monitoring for the Esc listener. During a run, choose **画面操作の記録 → ライブを見る**. Documents and personal information may be visible. Pressing Esc twice within one second interrupts the operation and ends the feed.

Set `desktop_call_timeout_ms` in the config file to limit each model call. The default is 15000 ms. An expired call stops without retry and reports `actor_timeout` for actions or screen answers, or `decision_timeout` for judgments. Inspect individual steps in `.hrns/desktop-use/<run>/steps.jsonl`.
For an independent review, check `decisions.actor_gate.risk_level.category` for a fixed label such as `delete` or `none`. The log omits the reviewer's free-text reason.
When a button in the pinned window passes the other safety checks and only its effect is unclear, hrns can press it. The log keeps `unclear_effect` as the category and records `unclear_effect_allowed` in `gate_reason`.

If a button moves before a model-selected background press, hrns can inspect the window and ask the model to choose again up to twice per step. The new selection must uniquely match the original role and label and pass the safety checks again. The step records discarded attempts in `recoveries`.

If some child control metadata is unreadable, a background press can still go to independent review once hrns has checked all targeted apps for modals. The reviewer distinguishes the selected button from nearby controls when judging navigation or applying requested app settings. If the modal check fails, even a favorable review cannot authorize an automatic press.

For other pinned apps, hrns checks every entry in the window list and the focused and main window references. It checks direct children only for windows that can host sheets, so it skips individual icons when Finder lists the desktop. If another pinned app leaves `modal_check` at `unknown`, look for `modal_unknown` in the step log. It gives the first app whose check failed (`app_index`, starting at 1) and the reason code (`reason`).

If pressing a save or commit button changes the screen, hrns skips a second press of the same button until another input occurs in that window. It records `repeat_commit` in `gate_reason` and checks the screen again.

If a run stops with `completion_unconfirmed`, check `completion_check` in the last step. For example, `no_evidence` means the fresh observation showed no evidence of an effect. `reground_visual` means the verifier requested another look at the screen.

The verifier sees screen echoes of read values and edits absent from the goal as stable placeholders, with surrounding text preserved. It receives images only when those values cannot be visible. When local evidence shows an effect, an external-block judgment uses one of the three attempts before stopping.

Add `--voice` or type `/voice` in the TUI. Allow Microphone and Speech Recognition. Press Ctrl+T to start recording and again to finish. Type `/voice` to disable it. Recognition runs on the Mac. By default, final transcripts go to the parent model. The Mac speaks short replies. Say “stop stop” or press Esc twice to stop.

The system locale is the default. Set `"voice_locale": "en-US"` to choose US English. With `"voice_mode": "open"`, continuous listening sends final transcripts, including background speech, to the decider except for local controls. Only speech with a `for_agent` probability of at least 0.70 is accepted. Speech cannot approve actions.

Set `"voice_target_app": "com.apple.TextEdit"` or another exact name or bundle ID to dedicate voice turns to one app and enable real actions. “Press Next” and “type Hello into Draft” skip model calls in push-to-talk mode when one control matches. Sending or deleting still requires on-screen approval. “What does this say?” sends no input. The session model may receive the window image and text to answer.

On macOS Full, use `--desktop-text APP -p TEXT` to issue the same direct commands without speech. For example, open a document in TextEdit and run `hrns --preset full --access full --extensions +desktop_use --desktop-text com.apple.TextEdit -p 'Scroll down.'` to scroll it. This enables real actions. Actions requiring approval stop with `confirmation_required`.

Requests such as “Enable dark mode if it is off” go to the planner with the current screen state. Watching a percentage and enabling a setting when it crosses a threshold requires a single app in `background` mode.

To copy a field between running apps, leave their windows in the background and repeat `--desktop-text`, for example `--desktop-text com.apple.TextEdit --desktop-text com.apple.Safari`. For voice use `voice_target_apps`. Limit the parent to up to four apps with `desktop_target_apps` and give each app its own `desktop_ax_targets` list. An empty list makes the source read-only. The app set stays fixed. Copies use run memory and leave the pasteboard unchanged. The actor can extract fields from a table or log and fill them in across tabs. It receives the values it reads and the latest static text from each observed app. Sending still requires confirmation and stops the multi-app run.

When filling a web form, hrns checks all edited fields after each change and again before saving, even if the page renumbers its controls. For multiline text, hrns sets the value directly through Accessibility and never presses Return. If it cannot verify the text, it stops before saving the draft.

For a form in background Safari, hrns selects the entire field, checks focus and the original value, and writes once. If Safari comes forward after selection, hrns stops before writing. If it cannot confirm the value, it stops with `effect_not_observed` without retrying by keyboard. A matching value does not prove the page received an input event.

When Safari is the only target, hrns rechecks earlier entries before the next edit, save, or submission on the same form. When a search changes the page, hrns stops tracking the previous page's fields. It can open a result even if the search box has cleared.

When adding amounts in Calculator for an expense draft in Safari, hrns checks for a display change after each keypad press. If it cannot observe the change, it stops with `effect_not_observed` before copying the total. A final check uses the reads and actions recorded for each app. If it cannot confirm the whole task, the run stops with `completion_unconfirmed`. Keep all target windows open in the background until the run ends.

Set `"desktop_ax_targets": []` in the parent config to allow answers only. The model may receive window text, an image and the selection state of radio buttons and checkboxes. Use `"desktop_ax_targets": [["AXButton", "Next"]]` to restrict background input to controls with that exact role and label. Open the desired System Settings pane first. You can ask a screen question about it or use the answer-only setting. If Accessibility leaves the selection unclear, the model also receives the target window image when available. All input to System Settings stays blocked. Other protected apps remain unavailable.

When requested, hrns can apply app settings, mark items read or resolved, toggle features, set flags or bookmarks and export to a new local file without separate approval. The request alone never authorizes external sending or sharing, deletion, file replacement, payment, purchases, subscriptions, credential use, permission grants or approval of money or access.

In background mode, radio buttons, checkboxes and pop-ups on an attached sheet go through the usual safety checks. A local export or app settings sheet can also use its default confirmation button. The covered window and destructive controls stay protected. Printing, sharing, replacement and Save As or new-file sheets outside export remain blocked.

In a single-app run, if a scope mismatch stops a step with `target_denied`, compare the role and label in `denied_target` with the pairs in `desktop_ax_targets` in the step log. Typed values stay out of the log.

With multiple apps, the model sees which apps are read-only and which IDs it may press in the current restricted app. On a scope denial, `denied_target` records only the role class and whether the target matched the list (`in_allowlist`). The role is `null` if the host blocked input before identifying a target.

With `"desktop_unattended": true`, background mode can attempt to save an existing local file. The worker checks the document and requires a single File → Save item with the plain Cmd+S shortcut and support for the Accessibility press action. It presses an enabled item.

If Save is disabled, the worker checks that the screen is unlocked and the app is inactive. It asks the app to make the document its main window and presses Save if it becomes enabled. If Save stays disabled or the press leaves the file’s modification time unchanged, the worker rechecks the document and permissions and sends Cmd+S once to the target process only.

During Save, a sheet, dialog or alert stops the run with `confirmation_required`. The worker leaves the panel untouched. Saving requires a change in the same file’s modification time. Missing timestamps stop the run with `effect_not_observed`. If the timestamp remains unchanged after the process receives the shortcut, the worker stops with `unsupported_in_background`.

With Clef or Jev, when the actor reports completion after an action, hrns observes the window again. The decider compares the views before and after the last action, including web page text. If only the decider refuses completion, hrns can use one remaining actor call for a fresh review of the goal and observations. To catch copying errors, the same actor model receives the actual values read and entered. The completion check by the decider, the action gate and the step log omit these values.

The review sends no images and cannot trigger another action. Shortened labels still allow review. If the last step shows `completion_review` as `incomplete`, check `completion_incomplete` for the first cause. Even when supported, the result is `answered` with `verified: false`. Missing evidence or a changed final view leaves completion unconfirmed.

If a background edit still shows the old value, hrns checks the same field up to three more times. It stops if the target changes or the field shows a value other than the old or requested text.

With Clef or Jev, try “Switch to the Billing tab and tell me the current balance.” After the action, hrns checks that the named tab is selected and returns a line of text from the current view. For failed answers, check `actor_failure` in the step log. After the helper starts, a draw failure disables the overlay in background mode and records the reason as `overlay_lost` in the affected step. Guide and drive stop on draw failures.

“Scroll down”, “find” and “undo” use background scroll areas and menu items by default. With `"desktop_allow_drive": true` they send keys to a focused target in front. Back, forward, reload and new tab are restricted to supported browsers. Open listening filters these commands first.

Ask the parent to use `operate_desktop` to preview focusing the document in TextEdit. The default `dry-run` returns a proposed action without sending input. Use `guide` for a hint above normal windows. It leaves the app inactive and the system pointer in place. Keep the control visible. Type a correction while the hint is showing to move the ring to another control. The ring can appear in screen recordings.

To stop a running desktop operation, type `Stop!` on its own in the TUI and press Enter. This interrupts a pending model response. Input already sent to the app stays in effect.

The chat model reviews actions and risk together using control labels. It can also receive a window image for visual goals or incomplete Accessibility data. Between commands, the worker checks the target and every value it entered earlier in the plan. If a value has changed, it stops the remaining commands and replans. Replanning includes the current image even if unchanged when the previous request included images or a visual check is needed. If a button opens a sheet or dialog, the worker verifies the result or replans.

A yellow ring and label mark the target before a cyan pointer glides there and pulses. In `drive`, the system pointer follows mouse actions. `key` and `type` leave it in place and send input to the focused control in the pinned foreground window. In your config, set `desktop_pointer_speed` to `slow`, `normal` (default), `fast` or `instant`. Set `desktop_feedback_ms` for the minimum highlight time (default 250 ms). In `background` with `desktop_unattended` enabled, hrns skips the remaining highlight wait. During a desktop run, say “slower” or “faster” on its own. The next steer check changes speed one level for the rest of the run. These phrases stay local.

Grant Input Monitoring for `background` Accessibility actions and for `drive`. Drive also requires `"desktop_allow_drive": true` in the parent configuration. Bring the target window to the front before starting so hrns can send it mouse and keyboard input. hrns never raises the window. Keep the whole pointer path within it, starting at the current cursor position. Before each move, click, scroll or drag event, hrns asks macOS Accessibility which element is at the point. A hit in another process or window stops the run with `unsupported_covered_window`. If hrns cannot verify the destination, it stops with `unsupported_pointer_target`. Only `drive` sends verified pointer events through the macOS HID tap. If macOS denies event posting at drive startup or before any HID event, hrns stops with `unsupported_post_event_access`. The pointer stays where the action leaves it. The step log's `pointer_hit` records the element's PID and role when available, without its value. If the step sent any pointer event, including a glide, `pointer_hit.tap` records `kCGHIDEventTap`. Keys go directly to the pinned PID and skip the pointer check. Earlier input may already have reached the app. Press Esc twice within one second to stop. A key, click or mouse movement over 12 pixels interrupts active drive.

In `drive`, `rename #N "new name.ext"` renames one listed local file while keeping its extension. An independent review precedes input. After the rename, hrns checks that the list shows the new name and the old name is gone.

A canvas drag in background mode stops with `mode_escalation_required`. The agent cannot switch modes on its own. In `drive`, both ends of a drag must lie on the same canvas or the same focusable image without a press action. If a browser exposes a canvas as a pressable image, the image must have keyboard focus, have no children and sit directly under the web area.

After moving to the start, the agent checks the original canvas immediately before each press, drag sample and release. The step log records the last pointer event’s source in `pointer_hit.source_state_id`. A drag uses `1` (HID system state) from press through release. The `pointer_hit.drag` record gives the number of gesture events created and posted, the last permission check and the cursor position immediately after the press, if available. A post does not prove the app received it. If the canvas looks unchanged after the drag, the run stops with `effect_not_observed`. Three consecutive steps without an action stop the run with `no_action`. An explicit wait counts as an action.

Each one-second wait for a screen change in the background uses one step. Type a follow-up and press Enter to end the wait early. The same app and control permissions apply. A follow-up cannot reopen a finished turn.

You can keep typing and moving the mouse in another app during `background` actions. Feedback sits just above the target window. Two separate unmodified Esc presses within one second cancel even unattended runs.

In supported apps, background can choose pop-up items, select table and outline rows, and switch tabs. If a multiline text area does not support `AXEnabled`, background can replace its contents when Accessibility confirms it is writable. Explicitly disabled fields stay blocked. Field replacement checks the entire resulting value. The model sees the last five actions and their effects for one app or the last twelve across multiple apps. With multiple apps, the actor receives static text from the first observation and can retry a button press only within the same app.

While locked, `background` and `dry-run` still capture the target window. Screen questions use that image. Background can invoke AX menu shortcuts and scroll using Page Up, Page Down or arrow keys sent only to the target process. Window controls under lock, a missing locked capture, drive and guide stop with `screen_locked`. A required image missing while unlocked gives `frames_unavailable`.

When consequences are significant or risk is uncertain, choose **Deny** on the Mac or **Allow once** after three seconds. A changed target or frame invalidates approval. Headless `-p` stops with `confirmation_required`. Mid-run notes go to the decision model and can stop the run or replace its goal between steps.
