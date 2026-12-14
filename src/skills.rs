mod frontmatter;

use crate::{
    config::Args,
    confined::{TextLines, TextPage},
    error::{Context, Result},
};
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet},
    fs,
    io::Read,
    path::{Component, Path, PathBuf},
    sync::atomic::{AtomicBool, Ordering},
};

pub(crate) const MAX_SKILLS: usize = 64;
pub(crate) const MAX_DIAGNOSTICS: usize = 128;
pub(crate) const MAX_SKILL_MD: usize = 64 * 1024;
pub(crate) const MAX_FRONTMATTER: usize = 16 * 1024;
pub(crate) const MAX_RESOURCES: usize = 64;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[allow(dead_code)]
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
#[allow(dead_code)]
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
    #[allow(dead_code)]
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
            let key = key.canonicalize().unwrap_or(key);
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
    #[allow(dead_code)]
    activated: RefCell<BTreeSet<String>>,
}

/// A project-only scan for the interface skeleton.
pub(crate) fn discover(roots: &Roots, cancelled: &AtomicBool) -> Discovery {
    let mut discovery = Discovery {
        skills: Vec::new(),
        diagnostics: Vec::new(),
        roots: Vec::new(),
        activated: RefCell::default(),
    };
    let workspace = roots
        .workspace
        .canonicalize()
        .unwrap_or_else(|_| roots.workspace.clone());
    for (root, display) in [".skills", ".agents/skills", ".claude/skills"]
        .into_iter()
        .enumerate()
    {
        if cancelled.load(Ordering::Relaxed) {
            break;
        }
        let path = workspace.join(display);
        let canonical = path.canonicalize();
        discovery.roots.push(RootStatus {
            scope: Scope::Project,
            display: display.into(),
            present: canonical.is_ok(),
        });
        match canonical {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
            Err(e) => {
                discovery.diagnostic("unreadable_root", display.into(), None, e.to_string());
                continue;
            }
            Ok(canonical) if canonical != path => continue,
            Ok(_) => {}
        }
        let entries = match fs::read_dir(&path) {
            Ok(entries) => entries,
            Err(e) => {
                discovery.diagnostic("unreadable_root", display.into(), None, e.to_string());
                continue;
            }
        };
        for entry in entries {
            if cancelled.load(Ordering::Relaxed) || discovery.skills.len() == MAX_SKILLS {
                break;
            }
            let entry = match entry {
                Ok(entry) => entry,
                Err(e) => {
                    discovery.diagnostic("unreadable_root", display.into(), None, e.to_string());
                    continue;
                }
            };
            if !entry.file_type().is_ok_and(|kind| kind.is_dir()) {
                continue;
            }
            let rel = PathBuf::from(entry.file_name()).join("SKILL.md");
            let file = path.join(&rel);
            let display_path = Path::new(display).join(&rel).to_string_lossy().into_owned();
            let dir_name = entry.file_name().to_string_lossy().into_owned();
            if roots
                .protected
                .iter()
                .any(|protected| file.starts_with(protected))
            {
                continue;
            }
            let frontmatter = match read_prefix(&file) {
                Ok(Some(bytes)) => bytes,
                Ok(None) => continue,
                Err(e) => {
                    discovery.diagnostic(
                        "unreadable_skill",
                        display_path,
                        Some(dir_name),
                        e.to_string(),
                    );
                    continue;
                }
            };
            let parsed = match frontmatter::parse(&String::from_utf8_lossy(&frontmatter)) {
                Ok(parsed) => parsed,
                Err((code, message)) => {
                    discovery.diagnostic(code, display_path, Some(dir_name), message);
                    continue;
                }
            };
            let name = parsed.name.unwrap_or(dir_name);
            let Some(description) = parsed.description.filter(|text| !text.is_empty()) else {
                discovery.diagnostic(
                    "missing_description",
                    display_path,
                    Some(name),
                    "Expected a description".into(),
                );
                continue;
            };
            if discovery.get(&name).is_some() {
                continue;
            }
            discovery.skills.push(Skill {
                name,
                description,
                scope: Scope::Project,
                model_invocable: !parsed.disable_model_invocation,
                display_path,
                dir: entry.path().to_string_lossy().into_owned(),
                license: None,
                compatibility: None,
                metadata: Vec::new(),
                allowed_tools: Vec::new(),
                root,
                rel,
                identity: (0, 0),
            });
        }
    }
    discovery
}

fn read_prefix(path: &Path) -> Result<Option<Vec<u8>>> {
    use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
    let file = match fs::OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)
    {
        Ok(file) => file,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(e.into()),
    };
    let metadata = file.metadata()?;
    if !metadata.is_file() || metadata.nlink() != 1 {
        return Ok(None);
    }
    let mut bytes = Vec::new();
    file.take(MAX_FRONTMATTER as u64).read_to_end(&mut bytes)?;
    Ok(Some(bytes))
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
        code: &'static str,
        path: String,
        skill: Option<String>,
        message: String,
    ) {
        if self.diagnostics.len() < MAX_DIAGNOSTICS {
            self.diagnostics.push(Diagnostic {
                level: Level::Error,
                code,
                path,
                skill,
                message,
            });
        }
    }

    #[allow(dead_code)]
    pub(crate) fn activate(&self, name: &str) -> Result<Activation> {
        let skill = self
            .get(name)
            .ok_or_else(|| err!("skill {name} is no longer available"))?;
        let (raw, sha256) = skill.read_document()?;
        let parsed = frontmatter::parse(&raw).map_err(|(_, message)| err!("{message}"))?;
        let dir = Path::new(&skill.dir);
        let mut resources = Vec::new();
        collect_resources(dir, Path::new(""), 2, &mut resources)?;
        let resources_truncated = resources.len() > MAX_RESOURCES;
        resources.truncate(MAX_RESOURCES);
        self.activated.borrow_mut().insert(name.to_owned());
        Ok(Activation {
            name: name.to_owned(),
            scope: skill.scope,
            dir: skill.dir.clone(),
            body: raw[parsed.body_offset..].to_owned(),
            resources,
            resources_truncated,
            sha256,
        })
    }

    #[allow(dead_code)]
    pub(crate) fn mark_active(&self, name: &str, sha256: &str) -> Result<()> {
        let skill = self
            .get(name)
            .ok_or_else(|| err!("skill {name} is no longer available"))?;
        let (_, current_sha) = skill.read_document()?;
        if current_sha != sha256 {
            bail!("skill {name} has changed");
        }
        self.activated.borrow_mut().insert(name.to_owned());
        Ok(())
    }

    #[allow(dead_code, unused_variables)]
    pub(crate) fn read_lines(
        &self,
        name: &str,
        rel: &str,
        first: u64,
        last: Option<u64>,
        allocation: usize,
    ) -> Result<TextLines> {
        bail!("not implemented");
    }

    #[allow(dead_code, unused_variables)]
    pub(crate) fn read_page(
        &self,
        name: &str,
        rel: &str,
        offset: u64,
        limit: usize,
    ) -> Result<TextPage> {
        bail!("not implemented");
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

impl Skill {
    fn read_document(&self) -> Result<(String, String)> {
        let path = Path::new(&self.dir).join("SKILL.md");
        let raw = crate::storage::read_bounded(&path, MAX_SKILL_MD)
            .context(&format!("cannot read skill {}", self.name))?;
        let sha256 = format!("{:x}", Sha256::digest(raw.as_bytes()));
        Ok((raw, sha256))
    }
}

fn collect_resources(
    dir: &Path,
    rel: &Path,
    depth: usize,
    resources: &mut Vec<String>,
) -> Result<()> {
    let mut entries = fs::read_dir(dir.join(rel))?.collect::<std::io::Result<Vec<_>>>()?;
    entries.sort_by_key(|entry| entry.file_name());
    for entry in entries {
        if resources.len() > MAX_RESOURCES {
            break;
        }
        let path = rel.join(entry.file_name());
        let kind = entry.file_type()?;
        if kind.is_dir() && depth > 1 {
            collect_resources(dir, &path, depth - 1, resources)?;
        } else if kind.is_file() && path != Path::new("SKILL.md") {
            resources.push(path.to_string_lossy().into_owned());
        }
    }
    Ok(())
}
