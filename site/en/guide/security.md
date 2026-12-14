# Security

hrns works on files and runs commands within the authority granted at startup. Ordinary runs proceed without per-action confirmation. For an inspection task, restrict the session when you launch it.

```sh
hrns --root . --read-only -p "Explain what the configuration files do"
```

## Command access levels

| `--access` value | What commands can access |
| --- | --- |
| `hermetic` (default) | The workspace and required tools. Outbound TCP and UDP are normally blocked, including loopback. On macOS, commands can also read and write shared `/tmp`. |
| `workspace` | On macOS, commands can read broadly except for hrns's protected paths, and write in the workspace and private temporary directory. External network access is blocked. On Linux this uses the hermetic boundary. |
| `full` | Files and the network with the user's own permissions. Commands can read authentication files accessible to that user. |

Use `--no-exec` to disable commands. Use `--read-only` to also disable workspace and memory writes. Both modes still save session records. Child tasks, web workers and the daemon require `hermetic`. The Full edition and `--access full` are independent settings.

## Provider traffic and stored data

Source text and tool output that the model reads go to your selected provider. Conversations and run records stay in the workspace's `.hrns/` directory and may include file contents. Keep credentials out of prompts and workspace files. Store API keys in the parent's authentication store or point `HRNS_API_KEY_FILE` to a file outside the workspace. Avoid shared `/tmp` on macOS for key files.

File tools refuse access to hrns's managed paths and key file. A command running with full access can still read the user's files. Consider both the code you run and the repository you open when granting access.

## Extensions and confirmation

hrns labels project [Agent Skills](../extend/skills) as `source="repository"`. User skills take precedence on name collisions. The `allowed-tools` field is for reference, and bundled scripts run under the existing `exec` permissions. After activation, `read` can access files in a user skill's directory, while commands under `hermetic` cannot access it. Discovery skips symlinked roots.

hrns does not run Lua files just because they are present in a project. Only load or install plugins you trust, since extensions can call host APIs from inside the process. Select an [interaction policy](../extend/ask-when-needed) if you want confirmation for particular actions. Hostile code or mutually untrusted users require additional isolation under your control, such as separate OS accounts, VMs or hosts.
