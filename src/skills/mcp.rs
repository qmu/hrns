//! Static, content-bound MCP skill metadata. No resource bytes are loaded here.
use super::{MAX_SKILL_MD, frontmatter};
use crate::{
    error::{Context, Result},
    forms::{MAX_MCP_SKILL_FILES, McpSkillManifest, SkillFileBinding},
    mcp_security::{
        dispatcher::{self, Origin},
        sanitize,
    },
};
use serde_json::{Value, json};
use std::collections::{BTreeMap, BTreeSet};

pub(crate) const MAX_BYTES: u64 = 16 * 1024 * 1024;
pub(crate) const MAX_PER_SERVER: usize = 128;
pub(crate) const MAX_TOTAL: usize = 1024;
pub(crate) const MAX_CATALOG_BYTES: usize = 2 * 1024 * 1024;

fn segments(path: &str) -> bool {
    path.split('/').count() <= 16
        && path.split('/').all(|segment| {
            !matches!(segment, "" | "." | "..")
                && !segment.chars().any(|ch| {
                    ch.is_control()
                        || ch.is_whitespace()
                        || matches!(ch, '?' | '#' | '\\' | '@' | ':')
                })
                && segment.split('%').skip(1).all(|escaped| {
                    escaped
                        .get(..2)
                        .filter(|hex| hex.bytes().all(|byte| byte.is_ascii_hexdigit()))
                        .and_then(|hex| u8::from_str_radix(hex, 16).ok())
                        .is_some_and(|byte| !matches!(byte, 0 | b'.' | b'/' | b'\\'))
                })
        })
}

fn path(uri: &str) -> Result<&str> {
    uri.strip_prefix("skill://")
        .filter(|_| uri.len() <= 512)
        .context("invalid MCP skill URI")
}

pub(crate) fn entry_path(uri: &str) -> Result<&str> {
    path(uri)?
        .strip_suffix("/SKILL.md")
        .filter(|path| segments(path))
        .context("invalid MCP skill entry URI")
}

pub(crate) fn directory_uri(uri: &str) -> bool {
    uri == "skill://"
        || path(uri).is_ok_and(|path| segments(path.strip_suffix('/').unwrap_or(path)))
}

#[derive(Clone, Debug, PartialEq)]
pub(crate) struct RemoteSkill {
    pub(crate) origin: Origin,
    pub(crate) manifest: McpSkillManifest,
    frontmatter: Value,
}

impl RemoteSkill {
    pub(crate) fn parse(origin: &Origin, value: &Value) -> Result<Self> {
        let uri = value["uri"]
            .as_str()
            .context("MCP skill has no entry URI")?;
        let skill_path = entry_path(uri)?;
        let header = &value["frontmatter"];
        let name = header["name"].as_str().context("MCP skill has no name")?;
        let mut warnings = Vec::new();
        if frontmatter::validate_name(name, &mut warnings).is_err()
            || !warnings.is_empty()
            || skill_path.rsplit('/').next() != Some(name)
        {
            bail!("invalid MCP skill name");
        }
        if !header["description"]
            .as_str()
            .is_some_and(|s| !s.trim().is_empty() && s.chars().count() <= 1024)
            || header.to_string().len() > super::MAX_FRONTMATTER
            || header
                .get("disable-model-invocation")
                .is_some_and(|value| !value.is_boolean())
        {
            bail!("invalid MCP skill frontmatter");
        }
        if value["resources"] == "dynamic" {
            bail!("dynamic_skill_declined");
        }
        let rows = value["resources"]
            .as_array()
            .context("MCP skill has no static manifest")?;
        if !(1..=MAX_MCP_SKILL_FILES).contains(&rows.len()) {
            bail!("MCP skill resource count exceeds its bounds");
        }
        let prefix = format!("skill://{skill_path}/");
        let mut files = Vec::with_capacity(rows.len());
        let mut total = 0;
        for row in rows {
            let file_uri = row["uri"].as_str().context("MCP skill file has no URI")?;
            if file_uri.len() > 512 || !file_uri.strip_prefix(&prefix).is_some_and(segments) {
                bail!("invalid MCP skill file URI");
            }
            let size = row["size"]
                .as_u64()
                .context("invalid MCP skill file size")?;
            total = u64::checked_add(total, size)
                .filter(|size| *size <= MAX_BYTES)
                .context("MCP skill exceeds its byte limit")?;
            if file_uri == uri && size > MAX_SKILL_MD as u64 {
                bail!("MCP skill entry exceeds its byte limit");
            }
            let digest = row["digest"]
                .as_str()
                .and_then(|s| s.strip_prefix("sha256:"))
                .context("invalid MCP skill file digest")?;
            files.push(
                SkillFileBinding::new(file_uri.into(), digest.into(), size)
                    .map_err(|_| err!("invalid MCP skill file binding"))?,
            );
        }
        files.sort_unstable_by(|a, b| a.uri().cmp(b.uri()));
        let manifest = McpSkillManifest::try_new(
            origin.server_id.clone(),
            origin.connection_digest.clone(),
            skill_path.into(),
            uri.into(),
            dispatcher::digest(&serde_json::to_vec(header)?),
            files,
        )
        .map_err(|error| err!("invalid MCP skill manifest: {error:?}"))?;
        Ok(Self {
            origin: origin.clone(),
            manifest,
            frontmatter: header.clone(),
        })
    }

    pub(crate) fn snapshot(&self) -> Value {
        let files: Vec<_> = self.manifest.files().iter().map(|file| json!({
            "uri":file.uri(), "digest":format!("sha256:{}", file.sha256()), "size":file.bytes()
        })).collect();
        json!({"origin":self.origin, "skill":{
            "uri":self.manifest.entry_uri(), "frontmatter":self.frontmatter, "resources":files
        }})
    }

    pub(crate) fn from_snapshot(value: &Value) -> Result<Self> {
        let origin: Origin = serde_json::from_value(value["origin"].clone())?;
        Self::parse(&origin, &value["skill"])
    }

    pub(crate) fn model_invocable(&self) -> bool {
        self.frontmatter["disable-model-invocation"] != true
    }

    fn name(&self) -> &str {
        self.frontmatter["name"].as_str().unwrap()
    }

    pub(crate) fn description(&self) -> &str {
        self.frontmatter["description"].as_str().unwrap()
    }

    pub(crate) fn exposure_digest(&self) -> String {
        dispatcher::digest(self.snapshot().to_string().as_bytes())
    }

    #[allow(dead_code)] // P4-3 uses this to restrict active resource reads.
    pub(crate) fn owns(&self, uri: &str) -> bool {
        manifest_owns(&self.manifest, uri)
    }

    pub(crate) fn verify_frontmatter(&self, raw: &str) -> Result<()> {
        if raw.len() > MAX_SKILL_MD {
            bail!("MCP skill entry exceeds its byte limit");
        }
        let parsed =
            frontmatter::parse_strict(raw).map_err(|_| err!("invalid MCP skill frontmatter"))?;
        if parsed != self.frontmatter {
            bail!("MCP skill frontmatter differs from its manifest");
        }
        Ok(())
    }
}

pub(crate) fn manifest_owns(manifest: &McpSkillManifest, uri: &str) -> bool {
    manifest.files().iter().any(|file| file.uri() == uri)
        && !manifest.files().iter().any(|file| {
            file.uri() != manifest.entry_uri()
                && file.uri().ends_with("/SKILL.md")
                && uri.starts_with(file.uri().strip_suffix("SKILL.md").unwrap())
        })
}

#[derive(Clone)]
pub(crate) struct CatalogSkill {
    pub(crate) id: String,
    pub(crate) skill: RemoteSkill,
    pub(crate) approved: bool,
    collision: bool,
}

impl CatalogSkill {
    pub(crate) fn snapshot(&self) -> Value {
        json!({"id":self.id,"approved":self.approved,"collision":self.collision,"entry":self.skill.snapshot()})
    }

    pub(crate) fn from_snapshot(value: &Value) -> Result<Self> {
        let skill = RemoteSkill::from_snapshot(&value["entry"])?;
        let id = value["id"]
            .as_str()
            .filter(|id| id.len() <= 192 && id.starts_with(&format!("{}:", skill.origin.server_id)))
            .context("invalid saved MCP skill handle")?;
        Ok(Self {
            id: id.into(),
            skill,
            approved: value["approved"]
                .as_bool()
                .context("invalid saved MCP skill approval state")?,
            collision: value["collision"]
                .as_bool()
                .context("invalid saved MCP skill collision state")?,
        })
    }

    pub(crate) fn row(&self, tag: &str) -> String {
        let server = &self.skill.origin.server_id;
        let approved = if self.approved { "true" } else { "false" };
        let collision = if self.collision { "true" } else { "false" };
        let open = sanitize::opening(
            tag,
            server,
            &[
                ("id", &self.id),
                ("uri", self.skill.manifest.entry_uri()),
                ("approved", approved),
                ("collision", collision),
            ],
        );
        let desc = sanitize::label(server, self.skill.description(), 512);
        format!("\n{open}{desc}</{tag}>")
    }
}

pub(crate) fn namespace<'a>(
    entries: impl IntoIterator<Item = (RemoteSkill, bool)>,
    local: impl IntoIterator<Item = &'a str>,
) -> (Vec<CatalogSkill>, Vec<String>) {
    let local: BTreeSet<_> = local.into_iter().collect();
    let mut groups: BTreeMap<String, BTreeMap<String, usize>> = BTreeMap::new();
    let mut entries: Vec<_> = entries.into_iter().collect();
    entries.sort_unstable_by(|(a, _), (b, _)| {
        (&a.origin, a.manifest.entry_uri()).cmp(&(&b.origin, b.manifest.entry_uri()))
    });
    entries.dedup_by(|(a, _), (b, _)| {
        a.origin == b.origin && a.manifest.entry_uri() == b.manifest.entry_uri()
    });
    for (skill, _) in &entries {
        *groups
            .entry(skill.name().to_owned())
            .or_default()
            .entry(skill.origin.server_id.clone())
            .or_default() += 1;
    }
    let mut warnings = BTreeSet::new();
    let rows = entries
        .into_iter()
        .map(|(skill, approved)| {
            let server = &skill.origin.server_id;
            let name = skill.name();
            let origins = &groups[name];
            let same = origins[server] > 1;
            let cross = origins.len() > 1 || local.contains(name);
            if same {
                warnings.insert(format!("same_server_name_collision {server}:{name}"));
            }
            if cross {
                warnings.insert(format!(
                    "cross_origin_same_name {name} ({})",
                    origins
                        .keys()
                        .map(String::as_str)
                        .chain(local.contains(name).then_some("local"))
                        .collect::<Vec<_>>()
                        .join(", ")
                ));
            }
            let handle = if same {
                skill.manifest.skill_name()
            } else {
                name
            };
            let mut id = format!("{server}:{handle}");
            if id.len() > 192 {
                // A tilde cannot begin a legal short name. Full paths always include a slash.
                id = format!("{server}:~{}", dispatcher::digest(handle.as_bytes()));
            }
            CatalogSkill {
                id,
                skill,
                approved,
                collision: same || cross,
            }
        })
        .collect();
    (rows, warnings.into_iter().collect())
}

const CATALOG_FILE: &str = "skill-catalog.json";

pub(crate) fn keep_session_catalog(
    scope: &dispatcher::Scope,
    mode: &str,
    rows: &[CatalogSkill],
    warnings: &[String],
) -> Result<Value> {
    let rows: Vec<_> = rows.iter().map(CatalogSkill::snapshot).collect();
    let bytes = serde_json::to_vec(&json!({"rows":rows,"warnings":warnings}))?;
    if bytes.len() > MAX_CATALOG_BYTES + 256 * MAX_TOTAL {
        bail!("MCP skill session catalogue exceeds its byte limit");
    }
    scope.directory()?.write_private(CATALOG_FILE, &bytes)?;
    Ok(json!({"mode":mode,"sha256":dispatcher::digest(&bytes)}))
}

pub(crate) fn load_session_catalog(scope: &dispatcher::Scope, reference: &Value) -> Result<Value> {
    let sha256 = reference["sha256"].as_str().context("invalid MCP skill catalogue binding")?;
    read_session_catalog(scope, Some(sha256))
}

pub(crate) fn read_session_catalog(scope: &dispatcher::Scope, sha256: Option<&str>) -> Result<Value> {
    use std::io::Read;
    let limit = MAX_CATALOG_BYTES + 256 * MAX_TOTAL;
    let file = scope
        .existing_directory()?
        .private_file(CATALOG_FILE, libc::O_RDONLY | libc::O_NONBLOCK)?;
    let mut bytes = Vec::new();
    file.take(limit as u64 + 1).read_to_end(&mut bytes)?;
    if bytes.len() > limit || sha256.is_some_and(|hash| hash != dispatcher::digest(&bytes)) {
        bail!("MCP skill session catalogue binding changed");
    }
    Ok(serde_json::from_slice(&bytes)?)
}

#[cfg(test)]
#[path = "mcp_tests.rs"]
mod tests;
