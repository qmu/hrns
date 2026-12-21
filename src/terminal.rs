//! Full's interactive entry point. Runs the same worker and native controller.
use crate::{
    config::{Args, Config},
    error::{Context, Result},
};
use crossterm::{
    cursor,
    event::{self, Event, KeyCode, KeyEventKind, KeyModifiers, MouseEventKind},
    execute, queue,
    style::{self, Color},
    terminal::{self, BeginSynchronizedUpdate, Clear, ClearType, EndSynchronizedUpdate, EnterAlternateScreen, LeaveAlternateScreen},
};
use serde_json::{Value, json};
use std::{
    collections::{BTreeMap, BTreeSet, VecDeque},
    fs,
    io::{self, BufRead, IsTerminal, Read, Seek, SeekFrom, Write},
    os::unix::{
        fs::{DirBuilderExt, MetadataExt, OpenOptionsExt},
        ffi::OsStrExt,
        process::CommandExt,
    },
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{Arc, Mutex, atomic::AtomicBool, mpsc::{self, Receiver}},
    thread::JoinHandle,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
use unicode_segmentation::UnicodeSegmentation;
use crate::queue_continuation::{auto_completion_prompt, auto_job_summary_with_report, pipeline_readback_hint, repair_ready};
use crate::terminal_frame::{clip, safe};
#[cfg(test)]
use crate::queue_continuation::{auto_job_summary, auto_pipeline_recovery_receipt, auto_stopped_browser_receipt};
use unicode_width::UnicodeWidthStr;
use sha2::{Digest, Sha256};

#[cfg(all(feature = "full", test))]
use crate::interactive::models::same_connection_model;

mod input;
mod queue;
mod render;
mod run;
mod screen;
mod session;
pub(crate) use session::saved_transcript_text;
mod statusline;
mod tool_display;
mod views;
mod worker;

pub(crate) fn start_mcp_refresh(args: &Args,config:&Config) -> Result<(Process, mpsc::Receiver<WorkerMessage>)> {
    worker::start_with_queue_delivery(args, config,args.config.as_ref(), "", worker::TurnMode::McpRefresh, None, None, None, #[cfg(target_os="macos")] None)
}
pub(crate) static GEMINI_BROKER_KEY:std::sync::OnceLock<std::ffi::OsString>=std::sync::OnceLock::new();
use input::*;
pub(crate) use queue::*;
use render::*;
pub(crate) use run::*;
use screen::*;
pub(crate) use session::*;
use tool_display::*;
use views::*;
pub(crate) use worker::*;

#[cfg(test)]
mod tests;

#[cfg(test)]
pub(crate) fn test_skill_view_lines(data: &serde_json::Value) -> Vec<String> {
    views::DetailView::skills(data, 0).lines
}
