//! A short-lived handoff from the interactive parent to its turn worker.
use crate::confined::Confined;
use crate::error::{Context, Result};
use serde::{Deserialize, Serialize};
use std::{
    io::{Read, Write},
    path::Path,
    time::{Duration, SystemTime, UNIX_EPOCH},
};

const DIRECTORY: &str = "mcp-turn-input";
const PURPOSE: &str = "interactive-turn";
const LIMIT: usize = 128 * 1024;
const LIFETIME: Duration = Duration::from_secs(300);

#[derive(Serialize, Deserialize)]
pub(crate) struct DeferredTurn {
    pub(crate) original: Option<String>,
    pub(crate) input: DeferredInput,
}

#[derive(Serialize, Deserialize)]
pub(crate) enum DeferredInput {
    Text {
        user: String,
        attachments: Vec<String>,
    },
    Prompt(crate::mcp_client::PromptRequest),
}

impl DeferredTurn {
    pub(crate) fn external(original: Option<String>, text: String) -> Self {
        Self {
            original,
            input: DeferredInput::Text {
                user: String::new(),
                attachments: vec![text],
            },
        }
    }
}

#[derive(Serialize, Deserialize)]
struct Envelope {
    session: String,
    purpose: String,
    nonce: String,
    expires_at: u64,
    turn: DeferredTurn,
}

pub(crate) struct Handoff {
    dir: Confined,
    pub(crate) nonce: String,
}

impl Handoff {
    pub(crate) fn create(root: &Path, session: &str, turn: DeferredTurn) -> Result<Self> {
        if !crate::storage::valid_session(session) {
            bail!("invalid handoff session");
        }
        let dir = Confined::private_state(root)?.private_subdirectory(DIRECTORY, false)?;
        let mut random = [0u8; 16];
        getrandom::getrandom(&mut random).context("cannot allocate turn nonce")?;
        let nonce: String = random.iter().map(|byte| format!("{byte:02x}")).collect();
        let bytes = serde_json::to_vec(&Envelope {
            session: session.into(),
            purpose: PURPOSE.into(),
            nonce: nonce.clone(),
            expires_at: (SystemTime::now().duration_since(UNIX_EPOCH)? + LIFETIME).as_secs(),
            turn,
        })?;
        if bytes.len() > LIMIT {
            bail!("interactive turn handoff exceeds size limit");
        }
        let lock = lock(&dir)?;
        let mut file = dir.private_file(&nonce, libc::O_WRONLY | libc::O_CREAT | libc::O_EXCL)?;
        let handoff = Self { dir, nonce };
        let result = file.write_all(&bytes);
        drop(lock);
        result?;
        Ok(handoff)
    }

    pub(crate) fn consume(root: &Path, session: &str, nonce: &str) -> Result<DeferredTurn> {
        if !crate::storage::valid_session(session)
            || nonce.len() != 32
            || !nonce
                .bytes()
                .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
        {
            bail!("invalid turn handoff identity");
        }
        let dir = Confined::private_state_existing(root)?.open_private_subdirectory(DIRECTORY)?;
        let _lock = lock(&dir)?;
        let file = dir.private_file(nonce, libc::O_RDONLY | libc::O_NONBLOCK)?;
        let mut bytes = Vec::new();
        let read = file.take((LIMIT + 1) as u64).read_to_end(&mut bytes);
        let envelope = read.map_err(Into::into).and_then(|_| {
            if bytes.len() > LIMIT {
                bail!("interactive turn handoff exceeds size limit");
            }
            let envelope: Envelope = serde_json::from_slice(&bytes)?;
            Ok(envelope)
        });
        // A different session cannot consume a valid handoff. Corrupt records
        // are removed so that a failed worker startup cannot leave them behind.
        if envelope
            .as_ref()
            .is_ok_and(|value| value.session != session)
        {
            bail!("interactive turn handoff belongs to another session");
        }
        dir.remove_workspace_entry(nonce, false)?;
        let envelope = envelope?;
        if envelope.purpose != PURPOSE || envelope.nonce != nonce {
            bail!("interactive turn handoff binding changed");
        }
        if SystemTime::now().duration_since(UNIX_EPOCH)?.as_secs() >= envelope.expires_at {
            bail!("interactive turn handoff expired");
        }
        Ok(envelope.turn)
    }
}

fn lock(dir: &Confined) -> Result<std::fs::File> {
    // Operations under this lock only read/write one bounded local record.
    // Wait briefly for a concurrent consumer or cleanup to finish.
    for _ in 0..100 {
        if let Some(lock) = dir.try_workspace_lock()? {
            return Ok(lock);
        }
        std::thread::sleep(std::time::Duration::from_millis(5));
    }
    bail!("interactive turn handoff directory is busy")
}

impl Drop for Handoff {
    fn drop(&mut self) {
        // The final unlink is also the consumer's linearization point. If
        // cleanup wins, even a consumer that read the file cannot return it.
        if let Err(error) = self.dir.remove_workspace_entry(&self.nonce, false)
            && !error
                .downcast_ref::<std::io::Error>()
                .is_some_and(|error| error.kind() == std::io::ErrorKind::NotFound)
        {
            eprintln!("hrns: could not revoke interactive turn handoff: {error}");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[cfg(target_os = "macos")]
    #[test]
    fn web_desktop_grant_is_bound_to_the_live_pipe_and_prompt() {
        assert!(WorkerContext::channel(libc::S_IFIFO, (1,2), (1,2)));
        assert!(!WorkerContext::channel(libc::S_IFREG, (1,2), (1,2)));
        assert!(!WorkerContext::channel(libc::S_IFIFO, (1,3), (1,2)));
        let a = crate::config::Args::parse_from(["--access","full","--preset","full","-p","test"]
            .map(str::to_owned).into_iter()).unwrap().unwrap();
        let pid = unsafe { libc::getppid() };
        let plan = serde_json::json!({"session":a.session,"operation":"prompt","surface":"web",
            "preset":"full","bundle":"web","layers":[],"extensions":["desktop_use"],
            "standard_explicit":false,"skills":false,"access":"full","read_only":false,"allow_exec":true,
            "followup_ids":[],"desktop":{"parent":pid,"deadline_ns":crate::desktop::clock_ns()+5_000_000_000u64,"tailnet":false}});
        let check = |plan, pid| serde_json::from_value::<WorkerContext>(plan).unwrap().validate(&a, pid);
        assert!(check(plan.clone(), pid).is_ok());
        assert!(check(plan.clone(), pid+1).is_err());
        for patch in [serde_json::json!({"session":"elsewhere"}),serde_json::json!({"surface":"tui"}),
            serde_json::json!({"operation":"resume"}),serde_json::json!({"access":"workspace"}),
            serde_json::json!({"extensions":[]}),serde_json::json!({"followup_ids":["job"]}),
            serde_json::json!({"read_only":true}),serde_json::json!({"allow_exec":false})] {
            let mut changed = plan.clone();
            changed.as_object_mut().unwrap().extend(patch.as_object().unwrap().clone());
            assert!(check(changed, pid).is_err());
        }
    }

    #[test]
    fn turn_provenance_handoff_is_revoked_while_directory_is_locked() {
        let tmp = std::env::temp_dir().join(format!("hrns-turn-revoke-{}", std::process::id()));
        std::fs::create_dir_all(&tmp).unwrap();
        for cancelled in [false, true] {
            let handoff =
                Handoff::create(&tmp, "main", DeferredTurn::external(None, "pending".into()))
                    .unwrap();
            let nonce = handoff.nonce.clone();
            if cancelled {
                let lock = handoff.dir.workspace_lock().unwrap();
                drop(handoff);
                drop(lock);
                assert!(Handoff::consume(&tmp, "main", &nonce).is_err());
            } else {
                assert!(Handoff::consume(&tmp, "main", &nonce).is_ok());
            }
        }
        std::fs::remove_dir_all(tmp).unwrap();
    }

    #[test]
    fn user_boundary_handoff_is_bound_to_session_and_single_use() {
        let tmp = std::env::temp_dir().join(format!("hrns-turn-boundary-{}", std::process::id()));
        std::fs::create_dir(&tmp).unwrap();
        let handoff = Handoff::create(
            &tmp,
            "main",
            DeferredTurn::external(Some("/command".into()), "data".into()),
        )
        .unwrap();
        assert!(Handoff::consume(&tmp, "other", &handoff.nonce).is_err());
        let consumed = std::thread::scope(|scope| {
            let take = || Handoff::consume(&tmp, "main", &handoff.nonce);
            let first = scope.spawn(take);
            let second = take();
            [first.join().unwrap(), second]
        });
        let turns: Vec<_> = consumed.into_iter().filter_map(Result::ok).collect();
        assert_eq!(turns.len(), 1);
        assert_eq!(turns[0].original.as_deref(), Some("/command"));
        let pending = Handoff::create(
            &tmp,
            "main",
            DeferredTurn::external(None, "cancelled".into()),
        )
        .unwrap();
        let nonce = pending.nonce.clone();
        drop(pending);
        assert!(Handoff::consume(&tmp, "main", &nonce).is_err());
        assert!(
            Handoff::create(
                &tmp,
                "main",
                DeferredTurn::external(None, "x".repeat(LIMIT))
            )
            .is_err()
        );
        drop(handoff);
        std::fs::remove_dir_all(tmp).unwrap();
    }
}

// The launch pipe is separate from persisted input. Only the live hrns parent
// supplies selection and UI capabilities. Rebuild the plan against worker grants.
#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub(crate) struct WorkerContext {
    #[cfg(target_os="macos")]
    #[serde(default)]
    pub desktop: Option<crate::desktop::WebGrant>,
    #[cfg(target_os="macos")]
    #[serde(default)]
    pub voice: Option<(String,usize,Option<[u64;2]>)>,
    #[cfg(target_os="macos")]
    #[serde(default)]
    pub voice_key: Option<[u8;32]>,
    pub session: String,
    pub operation: String,
    pub surface: String,
    pub nonce: Option<String>,
    pub approval_session: Option<String>,
    pub preset: String,
    pub bundle: String,
    pub layers: Vec<serde_json::Value>,
    pub extensions: Vec<String>,
    pub standard_explicit: bool,
    pub skills: bool,
    pub access: String,
    pub read_only: bool,
    pub allow_exec: bool,
    pub followup_ids: Vec<String>,
}
impl WorkerContext {
    fn channel(mode: libc::mode_t, parent: (u64, u64), own: (u64, u64)) -> bool {
        mode & libc::S_IFMT == libc::S_IFIFO && parent == own
    }

    fn validate(&self, a: &crate::config::Args, _pid: i32) -> Result<&'static str> {
        let operation = match (
            a.compact,
            a.resume,
            a.tui_mcp_refresh,
            a.prompt.is_some(),
            a.turn_handoff.is_some(),
        ) {
            (true, false, false, false, false) => "compact",
            (false, true, false, false, false) => "resume",
            (false, false, true, false, false) => "refresh",
            (false, false, false, true, false) | (false, false, false, false, true) => "prompt",
            _ => bail!("invalid worker operation"),
        };
        if self.session != a.session
            || self.operation != operation
            || self.nonce != a.turn_handoff
            || self.approval_session != a.tui_approval_session
            || !matches!(self.surface.as_str(), "web" | "tui")
            || self.preset != a.preset
            || self.access != a.access.as_str()
            || self.read_only != a.read_only
            || self.allow_exec != a.allow_exec
            || self.skills != self.extensions.iter().any(|id| id == "skills")
            || (!self.followup_ids.is_empty() && operation != "prompt")
        {
            bail!("worker plan mismatch")
        }
        #[cfg(target_os="macos")]
        if let Some(grant) = self.desktop {
            if !grant.valid() || grant.parent != _pid || self.surface != "web" || operation != "prompt"
                || self.preset != "full" || self.access != "full" || !a.access_explicit
                || self.read_only || !self.allow_exec || !self.followup_ids.is_empty()
                || !self.extensions.iter().any(|s| s == "desktop_use")
            {
                bail!("invalid Web desktop grant")
            }
        }
        Ok(operation)
    }

    pub fn receive(a: &mut crate::config::Args) -> Result<()> {
        use std::os::unix::fs::MetadataExt;
        let pid = unsafe { libc::getppid() };
        #[cfg(target_os = "macos")]
        let parent = {
            unsafe extern "C" {
                fn proc_pidpath(pid: i32, buffer: *mut libc::c_void, size: u32) -> i32;
            }
            let mut path = [0u8; 4096];
            let n = unsafe { proc_pidpath(pid, path.as_mut_ptr().cast(), 4096) };
            if n <= 0 {
                bail!("missing worker parent")
            }
            std::fs::metadata(std::str::from_utf8(&path[..n as usize])?.trim_end_matches('\0'))?
        };
        #[cfg(not(target_os = "macos"))]
        let parent = std::fs::metadata(format!("/proc/{pid}/exe"))?;
        let own = std::fs::metadata(std::env::current_exe()?)?;
        let mut stat = std::mem::MaybeUninit::uninit();
        if unsafe { libc::fstat(0, stat.as_mut_ptr()) } != 0
            || !Self::channel(unsafe { stat.assume_init() }.st_mode,
                (parent.dev(), parent.ino()), (own.dev(), own.ino()))
            || !a.launched_by_hrns
            || a.task.is_some()
            || a.rpc
            || a.list_tools
            || a.web
            || a.daemon.is_some()
            || a.stdin_append
            || !a.json
            || a.parent_stdio
            || a.extensions.is_some()
        {
            bail!("invalid worker channel")
        }
        let mut pipe = std::io::stdin().lock();
        let mut len = [0; 4];
        pipe.read_exact(&mut len)?;
        let n = u32::from_be_bytes(len) as usize;
        if n > LIMIT {
            bail!("oversized worker plan")
        }
        let mut buf = vec![0; n];
        pipe.read_exact(&mut buf)?;
        let ctx: Self = serde_json::from_slice(&buf)?;
        let operation = ctx.validate(a, pid)?;
        #[cfg(target_os = "macos")]
        { a.desktop_grant = ctx.desktop; }
        #[cfg(not(target_os = "macos"))]
        let _ = operation;
        #[cfg(target_os="macos")]
        if let Some(key) = ctx.voice_key {
            if ctx.surface!="tui" || ctx.preset!="full" || !ctx.extensions.iter().any(|s|s=="desktop_use") {
                bail!("invalid voice channel")
            }
            crate::desktop::voice::spool::receive(&key)?;
        }
        #[cfg(target_os="macos")]
        if let Some((text,size,times)) = ctx.voice {
            if ctx.surface != "tui" || ctx.preset != "full" || operation != "prompt"
                || a.prompt.as_deref() != Some("[voice]") || !ctx.followup_ids.is_empty()
                || text.trim().is_empty() || text.len()>4096 || size>512*1024 {
                bail!("invalid voice turn")
            }
            a.voice_turn=true;
            a.voice_times=times;
            a.prompt=Some(text);
            if size>0 {
                let mut data=vec![0;size];
                pipe.read_exact(&mut data)?;
                crate::desktop::receive_frame(&data)?;
            }
        }
        a.web_worker = ctx.surface == "web";
        a.tui_ask_worker = !a.compact;
        a.ui_skills = ctx.skills;
        a.followup_ids = ctx.followup_ids;
        a.bundle.name = ctx.bundle;
        a.bundle.layers = ctx.layers;
        if ctx
            .extensions
            .iter()
            .any(|id| !crate::config::Args::known_extension(id))
        {
            bail!("invalid worker selection")
        }
        a.extensions = Some(ctx.extensions);
        a.explicit_standard = Some(ctx.standard_explicit);
        Ok(())
    }
}
