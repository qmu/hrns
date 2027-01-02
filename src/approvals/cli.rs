use super::{Proposal, Scope, now, records, store::Store, workspace_digest};
use crate::error::{Context, Result};
use std::{
    io::{self, IsTerminal, Write},
    path::{Path, PathBuf},
};

const USAGE: &str = "usage: hrns approvals list [--all] | show (mcp NAME | skill SERVER NAME_OR_URI) | approve (mcp NAME | skill SERVER NAME_OR_URI) [--ttl SECS] [--yes SHA256] | revoke (RECORD_ID | --skill SERVER[:NAME_OR_URI]) [--root DIR] ([OPTIONS] -- mcp NAME for names beginning with -)";

pub(crate) fn workspace_proposal(root: &Path, name: &str) -> Result<Proposal> {
    let declared = crate::mcp_client::declared_servers(root)?;
    let spec = declared
        .get(name)
        .filter(|spec| spec["_hrns_config_source"] == "workspace")
        .context("no matching workspace MCP server")?;
    super::proposal(root, name, spec).map(|(proposal, _)| proposal)
}

fn print(value: &impl serde::Serialize, json: bool) -> Result<()> {
    if json {
        println!("{}", serde_json::to_string(value)?);
    } else {
        println!("{}", serde_json::to_string_pretty(value)?);
    }
    Ok(())
}

pub(crate) fn run(mut words: impl Iterator<Item = String>) -> Result<()> {
    let action = words.next().context(USAGE)?;
    if matches!(action.as_str(), "approve" | "revoke")
        && (std::env::var_os("HRNS_IN_COMMAND").is_some()
            || std::env::var_os(crate::spawn::LAUNCHED).is_some())
    {
        bail!("approval mutations require a direct operator invocation");
    }
    let mut root = None;
    let mut yes = None;
    let mut ttl = None;
    let mut json = false;
    let mut all = false;
    let mut selector = None;
    let mut skill = None;
    let mut positional = Vec::new();
    while let Some(word) = words.next() {
        match word.as_str() {
            "--" => {
                positional.extend(words);
                break;
            }
            "--root" if root.is_none() => {
                root = Some(PathBuf::from(
                    words.next().context("--root requires a directory")?,
                ))
            }
            "--json" if !json => json = true,
            "--all" if action == "list" && !all => all = true,
            "--yes" | "--yes-digest" if action == "approve" && yes.is_none() => {
                yes = Some(
                    words
                        .next()
                        .context("--yes requires the displayed SHA-256 digest")?,
                )
            }
            "--ttl" if action == "approve" && ttl.is_none() => {
                ttl = Some(
                    words
                        .next()
                        .context("--ttl requires seconds")?
                        .parse::<u64>()?,
                )
            }
            "--skill" if action == "revoke" && skill.is_none() && selector.is_none() => {
                skill = Some(
                    words
                        .next()
                        .context("--skill requires SERVER[:NAME_OR_URI]")?,
                );
            }
            "--mcp" if action == "revoke" && selector.is_none() && skill.is_none() => {
                selector = Some(Some(words.next().context("--mcp requires a server name")?))
            }
            "--all-workspace" if action == "revoke" && selector.is_none() && skill.is_none() => {
                selector = Some(None)
            }
            value if !value.starts_with('-') => positional.push(word),
            _ => bail!("{USAGE}"),
        }
    }
    let explicit_root = root.is_some();
    let root = root.unwrap_or(std::env::current_dir()?).canonicalize()?;
    crate::task_roots::check(&root)?;
    let proposal = || match positional.as_slice() {
        [kind, name] if kind == "mcp" => workspace_proposal(&root, name),
        [kind, server, selector] if kind == "skill" => {
            super::skill_ref::inspect(&root, None, server, selector)
        }
        _ => bail!("{USAGE}"),
    };
    match (action.as_str(), positional.as_slice()) {
        ("list", []) => {
            let workspace = workspace_digest(&root)?;
            let rows: Vec<_> = records()?
                .into_iter()
                .filter(|row| {
                    (all || row.active(now()))
                        && (!explicit_root
                            || row.scope.workspace().is_none_or(|id| id == workspace))
                })
                .collect();
            let mut entries = rows
                .iter()
                .map(serde_json::to_value)
                .collect::<std::result::Result<Vec<_>, _>>()?;
            if all {
                for (name, spec) in crate::mcp_client::declared_servers(&root)? {
                    if spec["_hrns_config_source"] != "workspace"
                        || spec["disabled"] == true
                        || spec["enabled"] == false
                    {
                        continue;
                    }
                    match super::proposal(&root, &name, &spec) {
                        Ok((proposal, _))
                            if !rows.iter().any(|row| row.matches(&proposal, now())) =>
                        {
                            let mut value = serde_json::to_value(proposal)?;
                            value["status"] = serde_json::json!("pending");
                            entries.push(value);
                        }
                        Ok(_) => {}
                        Err(error) if crate::mcp_client::valid_name(&name) => {
                            eprintln!("workspace MCP server {name} unavailable: {error}")
                        }
                        Err(_) => eprintln!("invalid workspace MCP server name"),
                    }
                }
            }
            print(&entries, json)?;
        }
        ("show" | "inspect", [record_id]) => {
            let row = records()?
                .into_iter()
                .find(|row| &row.record_id == record_id)
                .context("no matching approval record")?;
            print(&row, json)?;
        }
        ("show" | "inspect", _) => print(&proposal()?, json)?,
        ("approve", _) => {
            let current = proposal()?;
            print(&current, json)?;
            match yes {
                Some(digest) if digest != current.binding_sha256 => {
                    bail!("approval digest does not match current content")
                }
                Some(_) => {}
                None => {
                    if !io::stdin().is_terminal() || !io::stdout().is_terminal() {
                        bail!(
                            "approval requires a terminal or --yes with the displayed SHA-256 digest"
                        );
                    }
                    print!(
                        "Approve persistent binding {}? Type yes: ",
                        current.binding_sha256
                    );
                    io::stdout().flush()?;
                    let mut answer = String::new();
                    io::stdin().read_line(&mut answer)?;
                    if answer.trim_end_matches(['\r', '\n']) != "yes" {
                        bail!("approval declined");
                    }
                }
            }
            if proposal()?.binding_sha256 != current.binding_sha256 {
                bail!("MCP approval target changed while approving");
            }
            let scope = Scope::Persistent {
                workspace_sha256: current.workspace_sha256.clone(),
            };
            let record = Store::open(true)?
                .context("approval store missing")?
                .grant(current, scope, ttl.unwrap_or(2_592_000))?;
            eprintln!(
                "Granted {} (expires {})",
                record.record_id, record.expires_unix
            );
        }
        ("revoke", []) if skill.is_some() => {
            let target = skill.unwrap();
            let (server, name) = target
                .split_once(':')
                .map_or((target.as_str(), None), |(server, name)| {
                    (server, Some(name))
                });
            if !crate::mcp_client::valid_name(server) {
                bail!("invalid MCP skill server");
            }
            let entry = name
                .filter(|name| name.starts_with("skill://"))
                .map(crate::skills::mcp::entry_path)
                .transpose()?;
            let matching = |row: &super::Record| {
                row.subject_kind == crate::forms::ApprovalSubjectKind::McpSkill
                    && row
                        .canonical_id
                        .strip_prefix("mcp-skill:")
                        .and_then(|id| id.split_once(':'))
                        .is_some_and(|(origin, path)| {
                            origin == server
                                && match (entry, name) {
                                    (Some(entry), _) => path == entry,
                                    (_, Some(name)) => {
                                        path == name || path.rsplit('/').next() == Some(name)
                                    }
                                    _ => true,
                                }
                        })
            };
            let workspace = workspace_digest(&root)?;
            let store = Store::open(false)?.context("no matching approval record")?;
            let scoped =
                |row: &super::Record| row.scope.workspace() == Some(&workspace) && matching(row);
            if name.is_some() {
                let rows = store.records()?;
                let ids: std::collections::BTreeSet<_> = rows
                    .records
                    .iter()
                    .filter(|row| scoped(row))
                    .map(|row| &row.canonical_id)
                    .collect();
                if ids.len() > 1 {
                    bail!("ambiguous MCP skill; specify its full entry URI");
                }
            }
            let rows = store.revoke(scoped)?;
            if rows.is_empty() {
                bail!("no matching approval record");
            }
            print(&rows, json)?;
        }
        ("revoke", values)
            if skill.is_none()
                && (selector.is_some() && values.is_empty()
                    || selector.is_none() && values.len() == 1) =>
        {
            let Some(store) = Store::open(false)? else {
                bail!("no matching approval record");
            };
            let workspace = workspace_digest(&root)?;
            let rows = store.revoke(|row| match &selector {
                None => row.record_id == values[0],
                Some(None) => row.scope.workspace() == Some(workspace.as_str()),
                Some(Some(name)) => row.canonical_id == format!("mcp-server:ws:{workspace}:{name}"),
            })?;
            if rows.is_empty() {
                bail!("no matching approval record");
            }
            print(&rows, json)?;
        }
        _ => bail!("{USAGE}"),
    }
    Ok(())
}
