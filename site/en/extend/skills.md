# Agent Skills

Agent Skills package reusable instructions in a `SKILL.md` file that hrns can load into a conversation. Name the directory after the skill and put `SKILL.md` and any supporting files inside it.

For example, create `~/.agents/skills/release-notes/SKILL.md`.

```markdown
---
name: release-notes
description: Draft release notes from Git history.
---
Group changes by their impact on users and cite the commits you used.
```

## Locations and precedence

hrns scans the following locations in order. The first skill with a given name wins, and later copies appear in diagnostics as `shadowed`. Project paths are relative to `--root`.

| Order | Scope | Location |
| --- | --- | --- |
| 1 | User | `~/.local/share/hrns/skills` |
| 2 | User | `~/.agents/skills` |
| 3 | User | `~/.claude/skills` |
| 4 | Project | `.skills` |
| 5 | Project | `.agents/skills` |
| 6 | Project | `.claude/skills` |

## Activating a skill

The Full terminal UI (`hrns`) and Web UI (`hrns --web`) enable skills by default. Use `--extensions -skills` or `--extensions none` to disable them.

- Open `/skills` to see discovery locations, skills and diagnostics. Use `/skills 2` to open a specific page. In the Web UI, you can also open スキル (Skills) from the session menu and use 入力欄に用意 (Prepare in composer) to draft an activation command.
- Use `/skill release-notes summarize the changes for v0.2` to activate a skill. If the name is free as a command, use `/release-notes summarize the changes for v0.2` as shorthand. Omit the request to apply the skill to the current conversation.
- The model can select a matching skill from its catalog and call `activate_skill`. Use a manual command to select skills with `disable-model-invocation: true`.
- The session fixes its available skill names at startup. If a skill is marked as available in a new session, use `/new`. Activated instructions stay in the conversation across compaction.

For direct headless runs in Standard or Full, opt in with `--extensions +skills`.

```sh
hrns --extensions +skills -p "/skill release-notes summarize the changes for v0.2"
```

Skills are unavailable in Minimum, child tasks, queue jobs and configurations with an external execution environment.

## Frontmatter

Start `SKILL.md` with frontmatter enclosed by `---` lines, followed by the instructions. A nonempty `description` is required. Omit `name` to use the directory name and receive a warning. Names allow up to 128 letters (ASCII), digits, dots, underscores and hyphens. A leading dot or hyphen is invalid. A directory name mismatch, a deviation from the standard name format, or a name of 65–128 characters produces a warning.

- Write top-level `key: value` at the start of a line. The parser accepts plain values, single and double quotes, `|` and `>` blocks (including `-` or `+` suffixes), indented continuation lines for plain values, and `#` comments. Double quotes support `\\`, `\"`, `\n`, `\t` and `\uXXXX` escapes.
- `metadata` accepts one level of `key: value` entries. `allowed-tools` accepts a space-separated value or a list of `- item` entries. `license` and `compatibility` are displayed when present.
- A single-line top-level plain value containing `: ` or ending in `:` is read as text with a `yaml_colon_fallback` warning. Trailing `#` comments are stripped as usual.
- `disable-model-invocation` accepts `true` and `false`. Values such as `yes` and `on` produce a warning and are treated as `false`. Unknown keys are ignored.
- Duplicate keys, anchors, aliases, tags, flow collections and deeper nesting cause the parser to skip the skill and report a diagnostic.

## Trust and access

The model sees project skills labelled `source="repository"`. Review the skill instructions in repositories you open. A user skill wins if it shares a name with a project skill.

`allowed-tools` is displayed for reference. Tool permissions come from the invocation. Running a bundled script requires the existing `exec` tool. After activation, `read` can access supporting files of a user skill, while commands under `hermetic` cannot access that directory. Discovery skips symlinked roots and rejects roots that overlap managed paths.

## Limits

- Discovery walks up to four levels below each root, up to 1,024 directories overall and up to 512 entries per directory. It skips dot-directories and `node_modules`, and stops descending when it finds `SKILL.md`.
- Discovery loads up to 64 skills and reports up to 128 diagnostics. It reads up to 16 KiB per file and 1 MiB overall. Descriptions are clipped at 1,024 characters, compatibility at 500 characters and metadata at 32 entries.
- Activation reads a `SKILL.md` of at most 64 KiB. The resource list reaches three levels and contains up to 64 entries. A session retains up to eight activation blocks, within the smaller of 32 KiB and one quarter of the context budget. Each block also has a tool output or input limit. hrns shortens the resource list first and refuses activation if the instructions still do not fit.
- The model's catalog fits within the remaining system prompt budget. Use `/skills` to see which skills are available in the current session.

## Deferred work

Future work includes a skills section in `hrns doctor`, adding the new roots to legacy `skill_load`, access from `subagent`, `delegate` and `fan`, enforcement of `allowed-tools`, `skills-ref`-level validation, a per-repository trust setting and opt-in support for symlinked user roots.

## Skills from MCP servers

In Full, enable catalogs from servers that support Skills over MCP with `--access full --extensions +skills,+mcp_servers`. MCP skill names include a server label, and local skills with the same name remain visible. The model can use `mcp_search` for larger catalogs. Headless sessions expose entries to the model only when a matching prior approval is valid. A headless resume stops before sending saved search results if any disclosed skill lacks a current persistent approval. The `/skills` view reads the current approval status when opened. This increment provides catalog and search support. MCP skill activation and approval controls follow in a later increment.
