#[cfg(feature = "full")]
pub(crate) mod mcp;
mod frontmatter;

use crate::{
    config::Args,
    confined::{EntryKind, ReadOnlyTree, TextLines, TextPage},
    error::{Context, Result},
};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet},
    io,
    path::{Component, Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};

pub(crate) const MAX_SKILLS: usize = 64;
pub(crate) const MAX_DIAGNOSTICS: usize = 128;
pub(crate) const MAX_SKILL_MD: usize = 64 * 1024;
pub(crate) const MAX_FRONTMATTER: usize = 16 * 1024;
pub(crate) const MAX_RESOURCES: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Scope {
    Project,
    User,
}

impl Scope {
    pub(crate) fn as_str(self) -> &'static str {
        match self {
            Self::Project => "project",
            Self::User => "user",
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Level {
    Warning,
    Error,
}

#[derive(Clone, Debug)]
#[allow(dead_code)]
pub(crate) struct Skill {
    pub name: String,
    pub description: String,
    pub scope: Scope,
    pub model_invocable: bool,
    pub display_path: String,
    pub dir: String,
    pub license: Option<String>,
    pub compatibility: Option<String>,
    pub metadata: Vec<(String, String)>,
    pub allowed_tools: Vec<String>,
    pub(crate) root: usize,
    pub(crate) rel: PathBuf,
    pub(crate) identity: (u64, u64),
}

#[derive(Clone, Debug)]
#[allow(dead_code)]
pub(crate) struct Diagnostic {
    pub level: Level,
    pub code: &'static str,
    pub path: String,
    pub skill: Option<String>,
    pub message: String,
}

#[allow(dead_code)]
pub(crate) struct RootStatus {
    pub scope: Scope,
    pub display: String,
    pub present: bool,
}

pub(crate) struct Roots {
    pub workspace: PathBuf,
    pub home: Option<PathBuf>,
    pub protected: Vec<PathBuf>,
}

impl Roots {
    pub(crate) fn for_args(args: &Args) -> Result<Self> {
        let home = std::env::var_os("HOME").map(PathBuf::from).filter(|path| {
            path.is_absolute() && !path.components().any(|part| part == Component::ParentDir)
        });
        let mut protected = crate::task_roots::managed_paths()?;
        if let Some(key) = std::env::var_os("HRNS_API_KEY_FILE").map(PathBuf::from) {
            let absolute = std::path::absolute(&key)?;
            let key = crate::task_roots::resolve_managed(&absolute).unwrap_or(absolute);
            if let Some(parent) = key.parent().filter(|parent| !parent.as_os_str().is_empty()) {
                protected.push(parent.to_owned());
            }
            protected.push(key);
        }
        Ok(Self {
            workspace: args.root.clone(),
            home,
            protected,
        })
    }
}

pub(crate) struct Discovery {
    pub skills: Vec<Skill>,
    pub diagnostics: Vec<Diagnostic>,
    pub roots: Vec<RootStatus>,
    #[allow(dead_code)] // Used by the runtime skills host.
    trees: Vec<ReadOnlyTree>,
    #[allow(dead_code)]
    activated: RefCell<BTreeSet<String>>,
}

const MAX_SCAN_DEPTH: usize = 4;
const MAX_DIRECTORIES: usize = 1024;
const MAX_ENTRIES: usize = 512;
const MAX_SCAN_BYTES: usize = 1024 * 1024;
const DOCUMENT: &str = "SKILL.md";

pub(crate) fn discover(roots: &Roots, cancelled: &AtomicBool) -> Discovery {
    let mut scan = Scan {
        discovery: Discovery {
            skills: Vec::new(),
            diagnostics: Vec::new(),
            roots: Vec::new(),
            trees: Vec::new(),
            activated: RefCell::default(),
        },
        cancelled,
        directories: 0,
        remaining: MAX_SCAN_BYTES,
    };
    let workspace = roots.workspace.canonicalize();
    let home = roots.home.as_ref().map(|path| path.canonicalize());
    for (scope, base, roots_in_scope) in [
        (
            Scope::User,
            home.as_ref(),
            [
                "~/.local/share/hrns/skills",
                "~/.agents/skills",
                "~/.claude/skills",
            ],
        ),
        (
            Scope::Project,
            Some(&workspace),
            [".skills", ".agents/skills", ".claude/skills"],
        ),
    ] {
        for display in roots_in_scope {
            let status = RootStatus {
                scope,
                display: display.into(),
                present: false,
            };
            let index = scan.discovery.roots.len();
            scan.discovery.roots.push(status);
            let Some(base) = base else { continue };
            if scan.stopped(display) {
                continue;
            }
            let relative = Path::new(display.strip_prefix("~/").unwrap_or(display));
            let tree = match base {
                Ok(base) => ReadOnlyTree::open(base, relative, &roots.protected),
                Err(error) if error.kind() == io::ErrorKind::NotFound && scope == Scope::User => {
                    Ok(None)
                }
                Err(error) => Err(io::Error::from(error.kind()).into()),
            };
            match tree {
                Ok(Some(tree)) => {
                    scan.discovery.roots[index].present = true;
                    let root = scan.discovery.trees.len();
                    scan.walk(scope, display, root, Path::new(""), &tree, 0);
                    scan.discovery.trees.push(tree);
                }
                Ok(None) => (),
                Err(error) => {
                    let code = if errno(error.as_ref()) == Some(libc::ELOOP) {
                        "symlink_skipped"
                    } else if error.to_string() == "skill root overlaps managed parent state" {
                        "managed_root"
                    } else {
                        "unreadable_root"
                    };
                    scan.discovery.diagnostic(
                        Level::Error,
                        code,
                        display.into(),
                        None,
                        match code {
                            "symlink_skipped" => "Skipped a symbolic link",
                            "managed_root" => "Skill root overlaps managed parent state",
                            _ => "Cannot open skill root",
                        }
                        .into(),
                    );
                }
            }
        }
    }
    scan.discovery
}

fn errno(error: &(dyn std::error::Error + Send + Sync + 'static)) -> Option<i32> {
    error.downcast_ref::<io::Error>()?.raw_os_error()
}

struct Scan<'a> {
    discovery: Discovery,
    cancelled: &'a AtomicBool,
    directories: usize,
    remaining: usize,
}

impl Scan<'_> {
    fn stopped(&mut self, path: &str) -> bool {
        if self.cancelled.load(Ordering::Relaxed) {
            return true;
        }
        if self.directories >= MAX_DIRECTORIES
            || self.remaining == 0
            || self.discovery.skills.len() >= MAX_SKILLS
        {
            self.discovery.scan_limit(path);
            return true;
        }
        false
    }

    fn walk(
        &mut self,
        scope: Scope,
        display: &str,
        root: usize,
        rel: &Path,
        dir: &ReadOnlyTree,
        depth: usize,
    ) {
        let display_dir = Path::new(display).join(rel);
        let display_dir = display_dir.to_string_lossy();
        if self.stopped(&display_dir) {
            return;
        }
        self.directories += 1;
        let path = Path::new(display).join(rel).join(DOCUMENT);
        let path = path.to_string_lossy();
        match dir.read_prefix(DOCUMENT, MAX_FRONTMATTER, MAX_SKILL_MD, &mut self.remaining) {
            Ok((bytes, clipped)) => {
                self.load(scope, root, rel, dir, &path, &bytes, clipped);
                if self.remaining == 0 || self.discovery.skills.len() == MAX_SKILLS {
                    self.discovery.scan_limit(&path);
                }
                return;
            }
            Err(error) if errno(error.as_ref()) == Some(libc::ENOENT) => (),
            Err(error) => {
                let (code, message) = match errno(error.as_ref()) {
                    Some(libc::ELOOP) => ("symlink_skipped", "Skipped a symbolic link"),
                    Some(libc::EFBIG) => ("file_too_large", "SKILL.md exceeds 64 KiB"),
                    _ => ("unreadable_skill", "Cannot read SKILL.md"),
                };
                self.discovery
                    .diagnostic(Level::Error, code, path.into(), None, message.into());
                return;
            }
        }

        let (entries, truncated) = match dir.entries(MAX_ENTRIES) {
            Ok(entries) => entries,
            Err(_) => {
                self.discovery.diagnostic(
                    Level::Error,
                    "unreadable_directory",
                    display_dir.into(),
                    None,
                    "Cannot list skill directory".into(),
                );
                return;
            }
        };
        if truncated {
            self.discovery.scan_limit(&display_dir);
        }
        for (name, kind) in entries {
            if !matches!(kind, EntryKind::Dir) || skip_entry(&name) {
                continue;
            }
            if self.stopped(&display_dir) {
                break;
            }
            if depth == MAX_SCAN_DEPTH {
                self.discovery.scan_limit(&display_dir);
                break;
            }
            let relative = rel.join(&name);
            match dir.subtree(Path::new(&name)) {
                Ok(child) => self.walk(scope, display, root, &relative, &child, depth + 1),
                Err(error) => {
                    let (code, message) = if errno(error.as_ref()) == Some(libc::ELOOP) {
                        ("symlink_skipped", "Skipped a symbolic link")
                    } else {
                        ("unreadable_directory", "Cannot open skill directory")
                    };
                    self.discovery.diagnostic(
                        Level::Error,
                        code,
                        Path::new(display)
                            .join(relative)
                            .to_string_lossy()
                            .into_owned(),
                        None,
                        message.into(),
                    );
                }
            }
        }
    }

    fn load(
        &mut self,
        scope: Scope,
        root: usize,
        rel: &Path,
        dir: &ReadOnlyTree,
        path: &str,
        bytes: &[u8],
        clipped: bool,
    ) {
        let result = self.parse_skill(scope, root, rel, dir, path, bytes, clipped);
        if let Err((code, message)) = result {
            if code == "scan_limit_reached" {
                self.discovery.scan_limit(path);
                return;
            }
            self.discovery.diagnostic(
                Level::Error,
                code,
                path.into(),
                rel.file_name()
                    .and_then(|name| name.to_str())
                    .map(str::to_owned),
                message,
            );
        }
    }

    fn parse_skill(
        &mut self,
        scope: Scope,
        root: usize,
        rel: &Path,
        dir: &ReadOnlyTree,
        path: &str,
        bytes: &[u8],
        clipped: bool,
    ) -> std::result::Result<(), (&'static str, String)> {
        let mut parsed = frontmatter::parse_prefix(bytes, clipped).map_err(|(code, message)| {
            if self.remaining == 0
                && clipped
                && matches!(code, "missing_frontmatter" | "file_too_large")
            {
                ("scan_limit_reached", "Skill scan limit reached".into())
            } else {
                (code, message)
            }
        })?;
        let absolute = dir
            .path()
            .context("missing skills directory path")
            .map_err(|_| ("unreadable_skill", "Cannot locate skill directory".into()))?;
        let dir_name = absolute.file_name().and_then(|name| name.to_str());
        let name = match parsed.name {
            Some(name) => {
                if dir_name != Some(name.as_str()) {
                    parsed.warnings.push((
                        "name_dir_mismatch",
                        "Skill name differs from its directory".into(),
                    ));
                }
                name
            }
            None => {
                let name = dir_name.unwrap_or_default();
                frontmatter::validate_name(name, &mut parsed.warnings)?;
                parsed
                    .warnings
                    .push(("missing_name", "Using the directory name".into()));
                name.to_owned()
            }
        };
        if let Some(winner) = self.discovery.get(&name) {
            self.discovery.diagnostic(
                Level::Warning,
                "shadowed",
                path.into(),
                Some(name),
                format!("Shadowed by {}", winner.display_path),
            );
            return Ok(());
        }
        for (code, message) in parsed.warnings {
            self.discovery.diagnostic(
                Level::Warning,
                code,
                path.into(),
                Some(name.clone()),
                message,
            );
        }
        let identity = dir
            .identity()
            .map_err(|_| ("unreadable_skill", "Cannot identify skill directory".into()))?;
        self.discovery.skills.push(Skill {
            name,
            description: parsed.description.unwrap_or_default(),
            scope,
            model_invocable: !parsed.disable_model_invocation,
            display_path: path.into(),
            dir: absolute.to_string_lossy().into_owned(),
            license: parsed.license,
            compatibility: parsed.compatibility,
            metadata: parsed.metadata,
            allowed_tools: parsed.allowed_tools,
            root,
            rel: rel.to_owned(),
            identity,
        });
        Ok(())
    }
}

fn skip_entry(name: &std::ffi::OsStr) -> bool {
    name.as_encoded_bytes().starts_with(b".") || name == "node_modules"
}

#[allow(dead_code)]
pub(crate) struct Activation {
    pub name: String,
    pub scope: Scope,
    pub dir: String,
    pub body: String,
    pub resources: Vec<String>,
    pub resources_truncated: bool,
    pub sha256: String,
}

impl Discovery {
    pub(crate) fn get(&self, name: &str) -> Option<&Skill> {
        self.skills.iter().find(|skill| skill.name == name)
    }

    fn diagnostic(
        &mut self,
        level: Level,
        code: &'static str,
        path: String,
        skill: Option<String>,
        message: String,
    ) {
        if self.diagnostics.len() == MAX_DIAGNOSTICS {
            return;
        }
        if self.diagnostics.len() == MAX_DIAGNOSTICS - 1
            && code != "scan_limit_reached"
            && !self
                .diagnostics
                .iter()
                .any(|diagnostic| diagnostic.code == "scan_limit_reached")
        {
            self.scan_limit(&path);
            return;
        }
        self.diagnostics.push(Diagnostic {
            level,
            code,
            path,
            skill,
            message,
        });
    }

    fn scan_limit(&mut self, path: &str) {
        if !self
            .diagnostics
            .iter()
            .any(|diagnostic| diagnostic.code == "scan_limit_reached")
        {
            self.diagnostic(
                Level::Warning,
                "scan_limit_reached",
                path.into(),
                None,
                "Skill scan limit reached".into(),
            );
        }
    }

    #[allow(dead_code)]
    fn with_skill_dir<T>(
        &self,
        name: &str,
        run: impl FnOnce(&Skill, &ReadOnlyTree) -> Result<T>,
    ) -> Result<T> {
        let skill = self
            .get(name)
            .ok_or_else(|| err!("skill {name} is no longer available"))?;
        let root = &self.trees[skill.root];
        let reopened;
        let dir = if skill.rel.as_os_str().is_empty() {
            root
        } else {
            reopened = root
                .subtree(&skill.rel)
                .context(&format!("skill {name} has changed"))?;
            &reopened
        };
        if dir.identity()? != skill.identity {
            bail!("skill {name} has changed");
        }
        run(skill, dir)
    }

    #[allow(dead_code)]
    pub(crate) fn activate(&self, name: &str) -> Result<Activation> {
        let activation = self.with_skill_dir(name, |skill, dir| {
            let (raw, sha256) = read_document(name, dir)?;
            let parsed = frontmatter::parse(&raw).map_err(|(_, message)| err!("{message}"))?;
            let mut inventory = Resources::default();
            inventory.collect(dir, Path::new(""), 1)?;
            Ok(Activation {
                name: name.to_owned(),
                scope: skill.scope,
                dir: skill.dir.clone(),
                body: raw[parsed.body_offset..].to_owned(),
                resources: inventory.paths,
                resources_truncated: inventory.truncated,
                sha256,
            })
        })?;
        self.activated.borrow_mut().insert(name.to_owned());
        Ok(activation)
    }

    #[allow(dead_code)]
    pub(crate) fn mark_active(&self, name: &str, sha256: &str) -> Result<()> {
        self.with_skill_dir(name, |_, dir| {
            let (_, current_sha) = read_document(name, dir)?;
            if current_sha != sha256 {
                bail!("skill {name} has changed");
            }
            Ok(())
        })?;
        self.activated.borrow_mut().insert(name.to_owned());
        Ok(())
    }

    #[allow(dead_code)]
    fn with_active_dir<T>(
        &self,
        name: &str,
        run: impl FnOnce(&ReadOnlyTree) -> Result<T>,
    ) -> Result<T> {
        if !self.activated.borrow().contains(name) {
            bail!("skill {name} is not active");
        }
        self.with_skill_dir(name, |_, dir| run(dir))
    }

    #[allow(dead_code)]
    pub(crate) fn read_lines(
        &self,
        name: &str,
        rel: &str,
        first: u64,
        last: Option<u64>,
        allocation: usize,
    ) -> Result<TextLines> {
        self.with_active_dir(name, |dir| dir.text_lines(rel, first, last, allocation))
    }

    #[allow(dead_code)]
    pub(crate) fn read_page(
        &self,
        name: &str,
        rel: &str,
        offset: u64,
        limit: usize,
    ) -> Result<TextPage> {
        self.with_active_dir(name, |dir| dir.text_page(rel, offset, limit))
    }

    #[allow(dead_code)]
    pub(crate) fn view(&self, session_state: Option<&Value>) -> Value {
        let state = session_state.map(|state| &state["skills"]);
        let skills: Vec<_> = self.skills.iter().map(|skill| {
            let in_session = state.is_none_or(|state| {
                ["catalog", "manual"].iter().any(|key| {
                    state[*key].as_array().is_some_and(|names| names.iter().any(|name| name == &skill.name))
                })
            });
            let active = state.and_then(|state| state["pins"].as_array())
                .is_some_and(|pins| pins.iter().any(|pin| pin["name"] == skill.name));
            json!({
                "name": skill.name, "description": skill.description, "scope": skill.scope.as_str(),
                "model_invocable": skill.model_invocable, "in_session": in_session, "active": active,
                "display_path": skill.display_path, "license": skill.license, "compatibility": skill.compatibility,
                "allowed_tools": skill.allowed_tools,
                "metadata": skill.metadata.iter().map(|(key, value)| (key, value)).collect::<BTreeMap<_, _>>(),
            })
        }).collect();
        let roots: Vec<_> = self.roots.iter().map(|root| {
            json!({"scope": root.scope.as_str(), "path": root.display, "present": root.present})
        }).collect();
        let diagnostics: Vec<_> = self
            .diagnostics
            .iter()
            .map(|diagnostic| {
                let level = match diagnostic.level {
                    Level::Warning => "warning",
                    Level::Error => "error",
                };
                json!({"level": level, "code": diagnostic.code, "path": diagnostic.path,
                "skill": diagnostic.skill, "message": diagnostic.message})
            })
            .collect();
        json!({
            "enabled": true, "reason": null, "session": session_state.and_then(|state| state["id"].as_str()).unwrap_or("main"),
            "page": 1, "pages": 1, "roots": roots, "skills": skills, "diagnostics": diagnostics,
        })
    }

    #[allow(dead_code)]
    pub(crate) fn commands(&self, taken: &dyn Fn(&str) -> bool) -> Vec<(String, String, String)> {
        self.skills
            .iter()
            .filter_map(|skill| {
                let command = format!("/{}", skill.name);
                if taken(&command) {
                    return None;
                }
                let description: String = skill.description.chars().take(60).collect();
                Some((
                    command,
                    format!("スキル · {description}"),
                    format!("/skill {} $ARGUMENTS", skill.name),
                ))
            })
            .collect()
    }
}

#[allow(dead_code)]
fn read_document(name: &str, dir: &ReadOnlyTree) -> Result<(String, String)> {
    let bytes = dir
        .read_bytes(DOCUMENT, MAX_SKILL_MD)
        .context(&format!("cannot read skill {name}"))?;
    let sha256 = format!("{:x}", Sha256::digest(&bytes));
    let raw = String::from_utf8(bytes).context("SKILL.md is not UTF-8")?;
    Ok((raw, sha256))
}

#[derive(Default)]
#[allow(dead_code)]
struct Resources {
    paths: Vec<String>,
    truncated: bool,
    directories: usize,
}

#[allow(dead_code)]
impl Resources {
    fn collect(&mut self, dir: &ReadOnlyTree, prefix: &Path, depth: usize) -> Result<()> {
        self.directories += 1;
        let (entries, truncated) = dir.entries(MAX_ENTRIES)?;
        self.truncated |= truncated;
        for (name, kind) in entries {
            if skip_entry(&name) || name == "__pycache__" {
                continue;
            }
            let path = prefix.join(&name);
            match kind {
                EntryKind::File if path != Path::new(DOCUMENT) => {
                    let Some(path) = path.to_str() else { continue };
                    if self.paths.len() == MAX_RESOURCES {
                        self.truncated = true;
                        break;
                    }
                    self.paths.push(path.to_owned());
                }
                EntryKind::Dir if depth < 3 => {
                    if self.directories == MAX_DIRECTORIES {
                        self.truncated = true;
                        break;
                    }
                    self.collect(&dir.subtree(Path::new(&name))?, &path, depth + 1)?;
                }
                _ => (),
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests;
