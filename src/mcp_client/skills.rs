//! Negotiated SEP-2640 metadata requests.
use super::{
    APP_MIME, APPS_EXTENSION, McpConnectionManager, Operation, START_TIMEOUT, Scope, Server,
};
use crate::{
    error::{Context, Result},
    skills::mcp::{self, RemoteSkill},
};
use serde_json::{Map, Value, json};
use std::collections::BTreeMap;

pub(crate) const SKILLS_EXTENSION: &str = "io.modelcontextprotocol/skills";
const REVISION: &str = "2026-07-28";
const LIST_PAGES: usize = 16;
const DIRECTORY_PAGES: usize = 8;

pub(super) fn is_skill_uri(uri: &str) -> bool {
    uri.as_bytes()
        .get(..8)
        .is_some_and(|prefix| prefix.eq_ignore_ascii_case(b"skill://"))
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct SkillsCapability {
    pub(crate) directory_read: bool,
}

pub(super) fn client_capabilities() -> Value {
    json!({"roots":{"listChanged":false},"extensions":{
        APPS_EXTENSION:{"mimeTypes":[APP_MIME]}, SKILLS_EXTENSION:{}
    }})
}

pub(super) fn client_info() -> Value {
    json!({"name":"hrns","version":env!("CARGO_PKG_VERSION")})
}

fn meta() -> Value {
    json!({
        "io.modelcontextprotocol/protocolVersion":REVISION,
        "io.modelcontextprotocol/clientInfo":client_info(),
        "io.modelcontextprotocol/clientCapabilities":client_capabilities()
    })
}

fn cache_deadline(page: &Value) -> Result<u64> {
    let ttl = page
        .get("ttlMs")
        .map(|value| value.as_u64().context("invalid MCP skills TTL"))
        .transpose()?
        .unwrap_or_default()
        .min(86_400_000);
    match page.get("cacheScope").and_then(Value::as_str) {
        Some("public" | "private") => Ok(unix_ms().saturating_add(ttl)),
        Some("session") | None if page.get("cacheScope").is_none_or(|v| v == "session") => Ok(0),
        _ => bail!("invalid MCP skills cache scope"),
    }
}

pub(super) fn unix_ms() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
        .try_into()
        .unwrap_or(u64::MAX)
}

#[derive(Default)]
pub(super) struct Listing {
    pub(super) skills: Vec<RemoteSkill>,
    pub(super) expires: u64,
    pub(super) warnings: Vec<String>,
}

impl Server {
    pub(crate) fn skills_capability(&self) -> Option<SkillsCapability> {
        self.offers["resources"].as_object()?;
        let extension = self.offers["extensions"][SKILLS_EXTENSION].as_object()?;
        Some(SkillsCapability {
            directory_read: extension.get("directoryRead") == Some(&Value::Bool(true)),
        })
    }

    fn skill_request(
        &mut self,
        scope: &Scope,
        operation: Operation,
        mut params: Value,
    ) -> Result<Value> {
        let capability = self
            .skills_capability()
            .context("MCP Skills extension unavailable")?;
        if operation == Operation::ResourcesDirectoryRead && !capability.directory_read {
            bail!("MCP skill directory reads unavailable");
        }
        params["_meta"] = meta();
        let answer = self.request(scope, operation, params, START_TIMEOUT)?;
        if answer["resultType"] != "complete" {
            bail!("incomplete MCP Skills result");
        }
        cache_deadline(&answer)?;
        Ok(answer)
    }

    pub(super) fn skills_list(&mut self, scope: &Scope) -> Result<Listing> {
        let mut listing = Listing {
            expires: u64::MAX,
            ..Listing::default()
        };
        let mut rows = BTreeMap::new();
        let mut cursor = None;
        let mut bytes = 0;
        for _ in 0..LIST_PAGES {
            let page = self.skill_request(
                scope,
                Operation::SkillsList,
                params(None, cursor.as_deref()),
            )?;
            listing.expires = listing.expires.min(cache_deadline(&page)?);
            for row in page["skills"]
                .as_array()
                .context("invalid MCP skills/list result")?
            {
                let skill = match RemoteSkill::parse(&self.origin, row) {
                    Ok(skill) => skill,
                    Err(_) if row["resources"] == "dynamic" => {
                        if listing.warnings.is_empty() {
                            listing
                                .warnings
                                .push(format!("{}: dynamic_skill_declined", self.name));
                        }
                        continue;
                    }
                    Err(_) => continue,
                };
                bytes += row.to_string().len();
                if rows.len() == mcp::MAX_PER_SERVER || bytes > mcp::MAX_CATALOG_BYTES {
                    listing.skills = rows.into_values().collect();
                    listing.warnings.push(format!(
                        "{}: MCP skill listing reached its bounds",
                        self.name
                    ));
                    return Ok(listing);
                }
                let uri = skill.manifest.entry_uri().to_owned();
                if rows.insert(uri, skill).is_some() {
                    bail!("duplicate MCP skill entry URI");
                }
            }
            cursor = next_cursor(&page)?;
            if cursor.is_none() {
                break;
            }
        }
        if cursor.is_some() {
            listing.warnings.push(format!(
                "{}: MCP skill pagination reached its bounds",
                self.name
            ));
        }
        listing.skills = rows.into_values().collect();
        Ok(listing)
    }

    pub(crate) fn select_skill(&mut self, scope: &Scope, selector: &str) -> Result<RemoteSkill> {
        if selector.starts_with("skill://") {
            return self.skill_get(scope, selector);
        }
        let mut matches = self.skills_list(scope)?.skills.into_iter().filter(|row| {
            let path = row.manifest.skill_name();
            path == selector || path.rsplit('/').next() == Some(selector)
                || selector.strip_prefix('~').is_some_and(|digest| super::dispatcher::digest(path.as_bytes()) == digest)
        });
        let skill = matches.next().context("MCP skill unavailable; use hrns approvals or specify the entry URI")?;
        if matches.next().is_some() {
            bail!("ambiguous MCP skill; specify its full entry URI");
        }
        self.skill_get(scope, skill.manifest.entry_uri())
    }

    pub(crate) fn skill_get(&mut self, scope: &Scope, uri: &str) -> Result<RemoteSkill> {
        mcp::entry_path(uri)?;
        let page = self.skill_request(scope, Operation::SkillGet, params(Some(uri), None))?;
        let skill = RemoteSkill::parse(&self.origin, &page["skill"])?;
        if skill.manifest.entry_uri() != uri {
            bail!("MCP skills/get returned a different entry URI");
        }
        Ok(skill)
    }

    pub(crate) fn skill_directory(
        &mut self,
        scope: &Scope,
        uri: &str,
    ) -> Result<Vec<(String, bool)>> {
        if !mcp::directory_uri(uri) {
            bail!("invalid MCP skill directory URI");
        }
        let mut rows = Vec::new();
        let mut cursor = None;
        let prefix = if uri.ends_with('/') {
            uri.to_owned()
        } else {
            format!("{uri}/")
        };
        for _ in 0..DIRECTORY_PAGES {
            let page = self.skill_request(
                scope,
                Operation::ResourcesDirectoryRead,
                params(Some(uri), cursor.as_deref()),
            )?;
            for row in page["resources"]
                .as_array()
                .context("invalid MCP skill directory result")?
            {
                if let Some(uri) = row["uri"].as_str().filter(|s| mcp::directory_uri(s))
                    && uri
                        .strip_prefix(&prefix)
                        .is_some_and(|child| !child.trim_end_matches('/').contains('/'))
                {
                    rows.push((uri.to_owned(), row["mimeType"] == "inode/directory"));
                }
                if rows.len() == 256 {
                    return Ok(rows);
                }
            }
            cursor = next_cursor(&page)?;
            if cursor.is_none() {
                break;
            }
        }
        Ok(rows)
    }
}

fn params(uri: Option<&str>, cursor: Option<&str>) -> Value {
    let mut params = Map::new();
    if let Some(uri) = uri {
        params.insert("uri".into(), json!(uri));
    }
    if let Some(cursor) = cursor {
        params.insert("cursor".into(), json!(cursor));
    }
    Value::Object(params)
}

fn next_cursor(page: &Value) -> Result<Option<String>> {
    page.get("nextCursor")
        .filter(|value| !value.is_null())
        .map(|value| {
            value
                .as_str()
                .filter(|cursor| !cursor.is_empty() && cursor.len() <= 4096)
                .map(str::to_owned)
                .context("invalid MCP Skills pagination cursor")
        })
        .transpose()
}

impl McpConnectionManager {
    pub(crate) fn disclosed_skill(
        &self,
        scope: &Scope,
        expected: &RemoteSkill,
    ) -> Result<RemoteSkill> {
        let bindings = super::dispatcher::tool_bindings(scope)?;
        let key = &expected.manifest.skill_id().0;
        let digest = expected.exposure_digest();
        let changed = || super::dispatcher::refuse(
            scope, &expected.origin, Operation::SkillGet, expected.manifest.entry_uri(),
            err!("MCP skill binding changed since disclosure; start a new session to rediscover it"),
        );
        if bindings.get(key) != Some(&digest) {
            return changed();
        }
        let current = self.with(
            scope,
            &expected.origin.server_id,
            Some(&expected.origin),
            true,
            |server| server.skill_get(scope, expected.manifest.entry_uri()),
        )?;
        if current.exposure_digest() != digest {
            return changed();
        }
        Ok(current)
    }

}

pub(super) struct ApprovedRead<'a> {
    pub(super) approval: &'a crate::approvals::skill_ref::ApprovedMcpSkill,
    pub(super) binding: &'a crate::forms::SkillFileBinding,
    pub(super) output: std::sync::Arc<std::fs::File>,
    pub(super) offset: u64,
}

pub(crate) fn approval_context(scope: &Scope) -> crate::approvals::skill_ref::ApprovalContext<'_> {
    use crate::approvals::skill_ref::ApprovalContext;
    scope
        .approval
        .as_ref()
        .map_or(ApprovalContext::PersistentOnly, |key| {
            ApprovalContext::Interactive {
                session_name: &key.session,
                session_nonce: &key.nonce,
            }
        })
}

pub(crate) fn interactive(scope: &Scope) -> bool {
    scope
        .approval
        .as_ref()
        .is_some_and(|key| key.live(&scope.root).unwrap_or(false))
}

pub(crate) fn approved(scope: &Scope, skill: &RemoteSkill) -> bool {
    crate::approvals::skill_ref::verify_mcp_skill(
        &scope.root,
        skill.manifest.clone(),
        None,
        approval_context(scope),
    )
    .is_ok_and(|result| result.is_some())
}

pub(crate) fn require_eager_approvals<'a>(
    scope: &Scope,
    rows: impl IntoIterator<Item = &'a mcp::CatalogSkill>,
) -> Result<()> {
    if !interactive(scope)
        && rows.into_iter().any(|row| {
            row.skill.model_invocable()
                && (!approved(scope, &row.skill)
                    || super::verify_scope_origin(scope, &row.skill.origin).is_err())
        })
    {
        // A headless resume must preserve the frozen request prefix or stop
        // before the prefix discloses an unapproved skill.
        bail!("MCP skill catalogue approval unavailable; review current content with hrns approvals");
    }
    Ok(())
}

pub(crate) fn require_search_history_approvals<R: AsRef<[mcp::CatalogSkill]>>(
    scope: &Scope,
    include_delivered: bool,
    rows: impl FnOnce() -> Result<R>,
) -> Result<()> {
    if interactive(scope) {
        return Ok(());
    }
    let (_, bindings) = super::dispatcher::view_bindings(scope)?;
    let searches: std::collections::BTreeSet<_> = bindings.iter().filter_map(|(key, digest)| {
        key.strip_prefix(super::SKILL_SEARCH_HISTORY)
            // Successful searches saved before the history binding used this key.
            .or_else(|| (include_delivered && key.starts_with("mcp-skill:")).then_some(key.as_str()))
            .map(|id| (id, digest))
    }).collect();
    if searches.is_empty() {
        return Ok(());
    }
    let rows = rows()?;
    let by_id: BTreeMap<_, _> = rows.as_ref().iter()
        .map(|row| (row.skill.manifest.skill_id().0.as_str(), &row.skill)).collect();
    if searches.iter().any(|(id, digest)| {
        by_id.get(id).is_none_or(|skill| {
            skill.exposure_digest() != **digest || !approved(scope, skill)
                || super::verify_scope_origin(scope, &skill.origin).is_err()
        })
    }) {
        bail!("MCP skill catalogue approval unavailable for saved search results; review current content with hrns approvals");
    }
    Ok(())
}

impl ApprovedRead<'_> {
    pub(super) fn verify(&self, origin: &super::Origin) -> Result<()> {
        let manifest = self.approval.manifest();
        if manifest.server_id() != origin.server_id
            || manifest.connection_digest() != origin.connection_digest
            || manifest
                .verify_file(
                    self.binding.uri(),
                    self.binding.sha256(),
                    self.binding.bytes(),
                )
                .is_err()
        {
            bail!("MCP skill resource is outside the approved manifest");
        }
        Ok(())
    }
}

pub(crate) struct VerifiedFiles {
    spool: std::sync::Arc<std::fs::File>,
    files: Vec<VerifiedFile>,
}

impl VerifiedFiles {
    pub(crate) fn entry_text(&self, uri: &str) -> Result<String> {
        use std::io::{Read, Seek, SeekFrom};
        let file = self.files.iter().find(|file| file.binding.uri() == uri)
            .context("entry absent from verified skill batch")?;
        let mut source = self.spool.as_ref();
        source.seek(SeekFrom::Start(file.offset))?;
        let mut text = String::new();
        source.take(file.binding.bytes()).read_to_string(&mut text)?;
        Ok(text)
    }
}

struct VerifiedFile {
    binding: crate::forms::SkillFileBinding,
    offset: u64,
}

impl Server {
    pub(crate) fn read_skill_file(
        &mut self, scope: &Scope, approval: &crate::approvals::skill_ref::ApprovedMcpSkill,
        uri: &str, exposure: &str,
    ) -> Result<String> {
        use std::io::{Read, Seek, SeekFrom};
        self.skills_capability().context("MCP Skills extension unavailable")?;
        let manifest = approval.manifest();
        if uri == manifest.entry_uri() || !mcp::manifest_owns(manifest, uri) {
            return super::dispatcher::refuse(scope, &self.origin, Operation::SkillResourceRead, uri,
                err!("undeclared or nested MCP skill resource; refresh the manifest and approval"));
        }
        let binding = manifest.files().iter().find(|file| file.uri() == uri)
            .context("missing approved skill file")?;
        let cache = crate::confined::Confined::private_state(&scope.root)?
            .private_subdirectory("mcp-skill-cache", false)?;
        let output = std::sync::Arc::new(cache.private_scratch()?);
        let read = ApprovedRead { approval, binding, output: output.clone(), offset: 0 };
        let mut cached = cache.private_file(&self.name, libc::O_RDONLY | libc::O_NONBLOCK)
            .ok().filter(|file| cached_header(file, exposure, manifest));
        if let Some(file) = &mut cached {
            let offset = manifest.files().iter().take_while(|file| file.uri() != uri)
                .map(|file| file.bytes()).sum::<u64>();
            file.seek(SeekFrom::Start(64 + offset))?;
        }
        self.verify_skill_file(scope, read, cached.as_mut())?;
        approval.revalidate(&scope.root, approval_context(scope), false)?;
        let mut file = output.as_ref();
        file.seek(SeekFrom::Start(0))?;
        let mut text = String::new();
        file.take(binding.bytes()).read_to_string(&mut text)?;
        Ok(text)
    }

    /// Return a private spool even on a cache hit so later same-UID cache
    /// modification cannot change the bytes handed to the caller.
    pub(crate) fn verify_skill_files(
        &mut self,
        scope: &Scope,
        skill: &RemoteSkill,
        approval: &crate::approvals::skill_ref::ApprovedMcpSkill,
    ) -> Result<VerifiedFiles> {
        use std::io::{Read, Seek, SeekFrom, Write};
        self.skills_capability()
            .context("MCP Skills extension unavailable")?;
        if approval.manifest() != &skill.manifest || skill.origin != self.origin {
            bail!("MCP skill approval binding changed");
        }
        let cache = crate::confined::Confined::private_state(&scope.root)?
            .private_subdirectory("mcp-skill-cache", false)?;
        let key = skill.exposure_digest();
        let mut stored = cache
            .private_file(&self.name, libc::O_RDONLY | libc::O_NONBLOCK)
            .ok()
            .filter(|file| cached_header(file, &key, &skill.manifest));
        let hit = stored.is_some();
        let spool = std::sync::Arc::new(cache.private_scratch()?);
        let mut output = spool.as_ref();
        let mut files = Vec::with_capacity(skill.manifest.files().len());
        let mut offset = 0;
        for binding in skill.manifest.files() {
            let read = ApprovedRead {
                approval,
                binding,
                output: spool.clone(),
                offset,
            };
            self.verify_skill_file(scope, read, stored.as_mut())?;
            if binding.uri() == skill.manifest.entry_uri() {
                output.seek(SeekFrom::Start(offset))?;
                let mut body = String::new();
                output.take(binding.bytes()).read_to_string(&mut body)?;
                skill.verify_frontmatter(&body)?;
            }
            files.push(VerifiedFile { binding: binding.clone(), offset });
            offset += binding.bytes();
        }
        approval.revalidate(&scope.root, approval_context(scope), false)?;
        if !hit {
            cache.write_private_with(&self.name, |destination| {
                destination.write_all(key.as_bytes())?;
                for file in &files {
                    output.seek(SeekFrom::Start(file.offset))?;
                    super::skills_stream::verify_bytes(output, &mut *destination, &file.binding)?;
                }
                Ok(())
            })?;
        }
        Ok(VerifiedFiles { spool, files })
    }

    fn verify_skill_file(
        &mut self,
        scope: &Scope,
        read: ApprovedRead<'_>,
        cached: Option<&mut std::fs::File>,
    ) -> Result<()> {
        use std::io::{Seek, SeekFrom};
        let Some(cached) = cached else {
            let params = json!({"uri":read.binding.uri()});
            self.exchange_inner(scope, Operation::SkillResourceRead, params, self.timeout, Some(read))?
                .map_err(|error| self.rpc_error(&error))?;
            return Ok(());
        };
        let exchange = super::Exchange {
            scope,
            origin: &self.origin,
            operation: Operation::SkillResourceRead,
            target: Some(read.binding.uri()),
            deadline: std::time::Instant::now() + self.timeout,
        };
        let verify = || {
            super::verify_scope_origin(scope, &self.origin)?;
            read.verify(&self.origin)
        };
        let ingress = super::dispatcher::approve_input(&exchange, verify)?;
        let exchange = super::Exchange {
            deadline: std::time::Instant::now() + self.timeout,
            ..exchange
        };
        super::dispatcher::dispatch_skill_read(
            &exchange, ingress.as_ref(), read.approval, verify,
            |guard| {
                drop(guard);
                let mut output = read.output.as_ref();
                output.seek(SeekFrom::Start(read.offset))?;
                super::skills_stream::verify_bytes(cached, &mut output, read.binding)
            },
            |_| "cache_verified",
        )
    }

}

fn cached_header(
    mut file: &std::fs::File,
    key: &str,
    manifest: &crate::forms::McpSkillManifest,
) -> bool {
    use std::io::Read;
    let expected = 64
        + manifest
            .files()
            .iter()
            .map(|file| file.bytes())
            .sum::<u64>();
    let mut header = [0; 64];
    file.metadata().is_ok_and(|meta| meta.len() == expected)
        && file.read_exact(&mut header).is_ok()
        && header == key.as_bytes()
}

pub(crate) fn prune_verified_cache(root: &std::path::Path) {
    let Ok(state) = crate::confined::Confined::private_state_existing(root) else {
        return;
    };
    let Ok(cache) = state.open_private_subdirectory("mcp-skill-cache") else {
        return;
    };
    let Ok(names) = cache.names(super::MAX_SERVERS * 2) else {
        return;
    };
    let Ok(declared) = super::declared_servers(root) else {
        return;
    };
    for name in names
        .iter()
        .filter_map(|name| name.to_str())
        .filter(|name| super::valid_name(name))
    {
        if !declared.contains_key(name) {
            let _ = cache.remove_private_leaf(name);
        }
    }
}

const SKILL_CACHE: &str = "tools-v4.json";

type SkillCatalogue = (Vec<RemoteSkill>, Vec<String>);

fn skill_origins(servers: &[super::ServerOffers]) -> Vec<&super::Origin> {
    servers.iter().filter(|server| server.offers_skills).map(|server| &server.origin).collect()
}

pub(crate) fn cached_skills(root: &std::path::Path, servers: &[super::ServerOffers]) -> Result<SkillCatalogue> {
    use std::io::Read;
    let origins = skill_origins(servers);
    let binding = super::dispatcher::digest(&serde_json::to_vec(&origins)?);
    let mut bytes = Vec::new();
    super::tool_cache(root)?
        .private_file(SKILL_CACHE, libc::O_RDONLY | libc::O_NONBLOCK)?
        .take(mcp::MAX_CATALOG_BYTES as u64 + 65537)
        .read_to_end(&mut bytes)?;
    if bytes.len() > mcp::MAX_CATALOG_BYTES + 65536 {
        bail!("MCP skills cache exceeds limit");
    }
    let saved: Value = serde_json::from_slice(&bytes)?;
    if saved["version"] != 4
        || saved["binding"] != binding
        || saved["expires"].as_u64().unwrap_or_default() <= unix_ms()
    {
        bail!("MCP skills cache expired");
    }
    let rows = saved["skills"]
        .as_array()
        .context("invalid MCP skills cache")?;
    if rows.len() > mcp::MAX_TOTAL {
        bail!("MCP skills cache exceeds limit");
    }
    let skills = rows
        .iter()
        .map(RemoteSkill::from_snapshot)
        .collect::<Result<Vec<_>>>()?;
    if skills.iter().any(|skill| !origins.contains(&&skill.origin)) {
        bail!("MCP skills cache origin changed");
    }
    Ok((skills, serde_json::from_value(saved["warnings"].clone())?))
}

impl McpConnectionManager {
    pub(crate) fn skill_catalogue(
        &self,
        scope: &Scope,
        servers: &[super::ServerOffers],
    ) -> Result<(Vec<RemoteSkill>, Vec<String>)> {
        use std::sync::mpsc;
        let origins = skill_origins(servers);
        if origins.is_empty() {
            return Ok((Vec::new(), Vec::new()));
        }
        if let Ok(cached) = cached_skills(&scope.root, servers) {
            return Ok(cached);
        }
        let binding = super::dispatcher::digest(&serde_json::to_vec(&origins)?);
        let cache = || super::tool_cache(&scope.root);

        let mut all = Vec::new();
        let mut warnings = Vec::new();
        let mut expires = u64::MAX;
        let mut bytes = 0;
        let mut limited = false;
        // Bound concurrent connection starts and consume result batches in origin order.
        for batch in origins.chunks(super::manager::MAX_STARTING) {
            let listings = std::thread::scope(|threads| {
                batch
                    .iter()
                    .map(|origin| {
                        let (tx, rx) = mpsc::sync_channel(1);
                        threads.spawn(move || {
                            let result = self.with(
                                scope,
                                &origin.server_id,
                                Some(origin),
                                false,
                                |server| server.skills_list(scope),
                            );
                            let _ = tx.send(result);
                        });
                        rx
                    })
                    .collect::<Vec<_>>()
                    .into_iter()
                    .map(|rx| rx.recv())
                    .collect::<Vec<_>>()
            });
            for (origin, listing) in batch.iter().zip(listings) {
                match listing {
                    Ok(Ok(Listing {
                        skills,
                        expires: until,
                        warnings: notes,
                    })) => {
                        expires = expires.min(until);
                        warnings.extend(notes);
                        for skill in skills {
                            bytes += skill.snapshot().to_string().len() + 1;
                            if all.len() == mcp::MAX_TOTAL || bytes > mcp::MAX_CATALOG_BYTES {
                                limited = true;
                                break;
                            }
                            all.push(skill);
                        }
                    }
                    _ => {
                        expires = 0;
                        warnings.push(format!(
                            "{}: MCP skill listing unavailable",
                            origin.server_id
                        ));
                    }
                }
            }
            if limited {
                warnings.push("MCP skill catalogue reached its bounds".into());
                break;
            }
        }
        if expires > unix_ms() {
            let skills: Vec<_> = all.iter().map(RemoteSkill::snapshot).collect();
            let saved = serde_json::to_vec(
                &json!({"version":4,"binding":binding,"expires":expires,"skills":skills,"warnings":warnings}),
            )?;
            if let Ok(cache) = cache() {
                let _ = cache.write_private(SKILL_CACHE, &saved);
            }
        }
        Ok((all, warnings))
    }
}

pub(super) fn forget_cache(root: &std::path::Path) {
    if let Ok(state) = crate::confined::Confined::private_state_existing(root)
        && let Ok(cache) = state.open_private_subdirectory("mcp-cache")
    {
        let _ = cache.remove_private_leaf(SKILL_CACHE);
    }
}

#[cfg(test)]
mod tests;
