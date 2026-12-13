# Ask when needed

In the Full terminal UI, ordinary work can proceed while operations such as an external push wait for a decision. To enable this behaviour, select `ask_when_needed` in a parent session that can run commands. The policy is opt-in.

```sh
hrns --access full --policy ask_when_needed --root .
```

You can also set `"policy": "ask_when_needed"` in a configuration file. The command-line option takes precedence. Loading this policy requires `--access full`.

## When a command needs confirmation

Ordinary commands run with `workspace` access. On macOS they can write to the workspace and temporary storage and cannot reach the external network. On Linux, commands at this level use the `hermetic` boundary. The policy also restricts file-tool writes to the workspace.

If a command needs the network or an outside write, the model can request the same command with `escalate=true` and a one-line `reason` of up to 512 bytes. The policy also prompts on the first call for recognized operations such as a push outside the workspace, `git reset --hard`, `git clean` and forced branch deletion. If it cannot verify the push destination, it refuses the command.

## Answer the prompt

Read the command, its reason and, for a push, the destination. Then choose a response.

| Key | Action |
| --- | --- |
| `1` | Allow this command once |
| `2` | When offered, allow the same simple command family for this conversation. A push must also match the destination |
| `3` or Esc | Deny the command |

Enter and silence do not grant approval. Compound shell commands are among the cases in which a conversation-wide grant is unavailable. The decision number, hash of the displayed text and response are recorded in `.hrns/witness.jsonl`.

## Headless outcomes

A `-p --json` invocation has no approval prompt. A command requiring approval is withheld. The `agent_outcome` record reports `status: "blocked"` and `reason: "approval_required"`, and the process exits with status 1. Custom policies can call `host.ask`, which returns `unavailable` when there is no supporting terminal UI. [Lua API reference](./lua-reference)
