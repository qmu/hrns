//! Composer state, slash and mention completion, prompt recall and wrapping.
use super::*;

#[derive(Default)]
pub(super) struct Input {
    pub(super) text: String,
    pub(super) cursor: usize,
    pub(super) preferred_col: Option<usize>,
    pub(super) slash_index: usize,
    pub(super) slash_hidden: bool,
    pub(super) killed: Option<String>,
    /// Long pastes, shown in the text as `[貼り付け #N: L 行]` and put back when the text is taken.
    pub(super) pastes: Vec<String>,
}

/// A paste of this many lines or characters is shown as one placeholder instead of filling the composer.
const PASTE_LINES: usize = 20;
const PASTE_CHARS: usize = 2000;
const PASTE_BYTES: usize = 128 * 1024;
impl Input {
    pub(super) fn new(text: String) -> Self {let cursor=text.len();Self{text,cursor,..Self::default()}}
    pub(super) fn insert(&mut self, text: &str) -> bool {
        let available=16384usize.saturating_sub(self.text.len());
        let end=text.grapheme_indices(true).map(|(index,part)|index+part.len())
            .take_while(|end|*end<=available).last().unwrap_or(0);
        self.text.insert_str(self.cursor,&text[..end]);self.cursor+=end;
        if self.cursor < self.text.len() {
            self.cursor=self.text.grapheme_indices(true).map(|(index,_)|index)
                .find(|index|*index>=self.cursor).unwrap_or(self.text.len());
        }
        self.preferred_col=None;
        end==text.len()
    }
    pub(super) fn left(&mut self) {
        self.preferred_col=None;
        if let Some((index,_))=self.text.grapheme_indices(true).take_while(|(index,_)|*index<self.cursor).last() {
            self.cursor=index;
        }
    }
    pub(super) fn right(&mut self) {
        self.preferred_col=None;
        self.cursor=self.text.grapheme_indices(true).map(|(index,_)|index)
            .find(|index|*index>self.cursor).unwrap_or(self.text.len());
    }
    pub(super) fn word_left(&mut self) {
        self.preferred_col=None;
        let mut found_word=false;
        for (index,part) in self.text[..self.cursor].grapheme_indices(true).rev() {
            let is_word=part.chars().any(|c|c.is_alphanumeric() || c=='_');
            if is_word {found_word=true;self.cursor=index;}
            else if found_word {break;}
            else {self.cursor=index;}
        }
    }
    pub(super) fn word_right(&mut self) {
        self.preferred_col=None;
        let mut crossed_nonword=self.text[self.cursor..].graphemes(true).next()
            .is_none_or(|part|!part.chars().any(|c|c.is_alphanumeric() || c=='_'));
        for (index,part) in self.text[self.cursor..].grapheme_indices(true) {
            let is_word=part.chars().any(|c|c.is_alphanumeric() || c=='_');
            if !is_word {crossed_nonword=true;}
            else if crossed_nonword {
                self.cursor+=index;
                return;
            }
        }
        self.cursor=self.text.len();
    }
    pub(super) fn delete_word_left(&mut self) {
        let end=self.cursor;
        self.word_left();
        if self.cursor<end {self.killed=Some(self.text[self.cursor..end].to_owned());}
        self.text.replace_range(self.cursor..end,"");
    }
    pub(super) fn line_start(&mut self) {
        self.cursor=self.text[..self.cursor].rfind('\n').map_or(0,|index|index+1);
        self.preferred_col=None;
    }
    pub(super) fn line_end(&mut self) {
        self.cursor+=self.text[self.cursor..].find('\n').unwrap_or(self.text.len()-self.cursor);
        self.preferred_col=None;
    }
    pub(super) fn delete_line_left(&mut self) {
        self.preferred_col=None;
        let start=self.text[..self.cursor].rfind('\n').map_or(0,|index|index+1);
        if start<self.cursor {self.killed=Some(self.text[start..self.cursor].to_owned());}
        self.text.replace_range(start..self.cursor,"");
        self.cursor=start;
    }
    pub(super) fn delete_line_right(&mut self) {
        self.preferred_col=None;
        let end=self.cursor+self.text[self.cursor..].find('\n').unwrap_or(self.text.len()-self.cursor);
        if self.cursor<end {self.killed=Some(self.text[self.cursor..end].to_owned());}
        self.text.replace_range(self.cursor..end,"");
    }
    /// Abandon the draft. Ctrl+Y brings it back.
    pub(super) fn discard(&mut self) {
        self.killed=Some(std::mem::take(&mut self.text));
        self.cursor=0;
        self.preferred_col=None;
    }
    pub(super) fn yank(&mut self) {
        if let Some(killed)=self.killed.clone()
            && self.text.len()+killed.len()<=16384 {
            self.insert(&killed);
        }
    }
    pub(super) fn backspace(&mut self) {
        let end=self.cursor;self.left();self.text.replace_range(self.cursor..end,"");
    }
    pub(super) fn delete(&mut self) {
        self.preferred_col=None;
        if self.cursor<self.text.len() {
            let end=self.text.grapheme_indices(true).map(|(index,_)|index)
                .find(|index|*index>self.cursor).unwrap_or(self.text.len());
            self.text.replace_range(self.cursor..end,"");
        }
    }
    pub(super) fn take(&mut self) -> String {
        self.cursor=0;self.preferred_col=None;self.killed=None;
        let text=std::mem::take(&mut self.text);
        let pastes=std::mem::take(&mut self.pastes);
        expand_pastes(&text,&pastes)
    }
    /// A paste: a long one becomes a placeholder (its text kept aside, up to 128 KiB); a short one is typed in.
    /// Returns false when something was cut.
    pub(super) fn paste(&mut self, text: &str) -> bool {
        let lines=text.lines().count();
        if lines < PASTE_LINES && text.chars().count() <= PASTE_CHARS { return self.insert(text); }
        let mut end=text.len().min(PASTE_BYTES);
        while !text.is_char_boundary(end) { end-=1; }
        self.pastes.push(text[..end].to_owned());
        let label=format!("[貼り付け #{}: {} 行]",self.pastes.len(),text[..end].lines().count());
        self.insert(&label) && end==text.len()
    }
    pub(super) fn vertical(&mut self, direction:i32, width:usize) -> bool {
        let width=width.max(1);
        let mut points=vec![(0usize,0usize,0usize)];
        let (mut row,mut col)=(0usize,0usize);
        for (index,part) in self.text.grapheme_indices(true) {
            if part=="\n" {row+=1;col=0;}
            else {
                let cells=if part=="\t" {4} else {part.width()};
                if col+cells>width && col>0 {row+=1;col=0;}
                col+=if cells>width {1} else {cells};
            }
            points.push((index+part.len(),row,col));
        }
        let Some((_,current_row,current_col))=points.iter().find(|(byte,_,_)|*byte==self.cursor).copied() else {return false};
        let target_row=if direction<0 {current_row.checked_sub(1)} else {Some(current_row+1)};
        let Some(target_row)=target_row else {return false};
        let desired=self.preferred_col.unwrap_or(current_col);
        let target=points.iter().filter(|(_,row,_)|*row==target_row)
            .min_by_key(|(_,_,col)|col.abs_diff(desired));
        if let Some((byte,_,_))=target {self.cursor = *byte;self.preferred_col=Some(desired);true} else {false}
    }
    pub(super) fn layout(&self, width: usize, rows: usize) -> (Vec<String>, usize, usize) {
        let lines = wrap(&safe(&self.text), width);
        let before = wrap(&safe(&self.text[..self.cursor]), width);
        let cursor_row = before.len().saturating_sub(1);
        let cursor_col = before.last().map_or(0, |line| line.as_str().width())
            .min(width.saturating_sub(1));
        let start = cursor_row.saturating_sub(rows.saturating_sub(1));
        (lines.into_iter().skip(start).take(rows).collect(), cursor_row-start, cursor_col)
    }
}

pub(super) use crate::interactive::{CommandCatalogue, IDLE_COMMANDS, RUNNING_COMMANDS, load_lua_commands};
use crate::{interactive::Conversation, skills::Skill};

pub(super) static LUA_COMMANDS: std::sync::OnceLock<std::sync::Mutex<Option<CommandCatalogue>>> = std::sync::OnceLock::new();
pub(super) static LUA_COMMAND_ERROR: std::sync::OnceLock<String> = std::sync::OnceLock::new();
/// Set by the TUI while its asynchronous catalogue is loading.
pub(super) static LUA_COMMANDS_LOADING: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub(super) fn wait_for_command_catalog() {
    if !LUA_COMMANDS_LOADING.load(std::sync::atomic::Ordering::Relaxed) { return; }
    let deadline = std::time::Instant::now() + Duration::from_secs(5);
    while LUA_COMMANDS.get().is_none() && LUA_COMMAND_ERROR.get().is_none() && std::time::Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(10));
    }
}
use crate::interactive::views::matching_files;

/// Completes a trailing `@query` to a workspace path; the path goes to the model as text.
pub(super) fn complete_mention(input: &mut Input, root: &Path) -> Option<Option<String>> {
    if input.cursor != input.text.len() { return None; }
    let query = input.text.rsplit(char::is_whitespace).next()?.strip_prefix('@')?.to_owned();
    let found = matching_files(root, &query);
    Some(match found.as_slice() {
        [] => Some("一致するファイルはありません。".into()),
        [only] => {
            for _ in query.chars() { input.backspace(); }
            // A path with a space is quoted, so it stays one mention (and one attached image).
            if only.contains(char::is_whitespace) { input.insert(&format!("\"{only}\"")); } else { input.insert(only); }
            input.insert(" ");
            None
        }
        many => Some(format!("候補 {} 件: {}", many.len(), many.iter().take(6).cloned().collect::<Vec<_>>().join("  "))),
    })
}

fn slash_prefix(input: &Input) -> Option<(&str, bool)> {
    if input.cursor != input.text.len() || !input.text.starts_with('/') {
        return None;
    }
    let skill = input.text.strip_prefix("/skill ");
    let prefix = skill.unwrap_or(&input.text);
    (!prefix.chars().any(char::is_whitespace)).then_some((prefix, skill.is_some()))
}

fn voice_menu(supported: bool) -> Option<String> {
    supported.then(|| "/voice".to_owned())
}

#[test]
fn edges_voice_menu_requires_support() {
    assert_eq!(voice_menu(false), None);
    assert_eq!(voice_menu(true).as_deref(), Some("/voice"));
}

pub(super) fn slash_candidates(
    input: &Input, running: bool, conversation: &Conversation,
) -> Vec<String> {
    let Some((prefix, skill_argument)) = slash_prefix(input) else { return Vec::new() };
    if skill_argument {
        if running { return Vec::new(); }
        return conversation.skills().iter()
            .filter(|skill| skill.name.starts_with(prefix))
            .map(|skill| format!("/skill {}", skill.name))
            .collect();
    }
    (if running { RUNNING_COMMANDS } else { IDLE_COMMANDS })
        .iter().map(|name| (*name).to_owned())
        .chain(voice_menu(cfg!(target_os="macos")))
        .chain(conversation.lua_commands().iter().filter(|_| !running).map(|item| item.0.clone()))
        .filter(|name| name.starts_with(prefix)).collect()
}

pub(super) fn slash_menu(
    input: &Input, running: bool, conversation: &Conversation,
) -> Vec<String> {
    if input.slash_hidden {return Vec::new();}
    let mut names=slash_candidates(input,running,conversation);
    if let Some(exact)=names.iter().position(|name|name==&input.text) {
        names[..=exact].rotate_right(1);
    }
    names
}

pub(super) fn skill_candidate<'a>(name: &str, skills: &'a [Skill]) -> Option<&'a Skill> {
    let name = name.strip_prefix("/skill ")?;
    skills.iter().find(|skill| skill.name == name)
}

pub(super) fn complete_slash(
    input: &mut Input, running: bool, conversation: &Conversation,
) -> Option<String> {
    let (_, skill_argument) = slash_prefix(input)?;
    let candidates = slash_candidates(input, running, conversation);
    if candidates.is_empty() { return Some("一致する TUI コマンドはありません。".into()); }
    if candidates.len() == 1 {
        let command = candidates[0].as_str();
        let suffix = command[input.text.len()..].to_owned();
        input.insert(&suffix);
        if skill_argument || conversation.skill_shorthand(command)
            || matches!(command, "/job" | "/queue-note" | "/queue" | "/pipeline"
                | "/harness" | "/session" | "/approve" | "/deny" | "/exec" | "/skill") {
            input.insert(" ");
        }
        return None;
    }
    let mut prefix = candidates[0].clone();
    for candidate in &candidates[1..] {
        while !candidate.starts_with(&prefix) { prefix.pop(); }
    }
    if prefix.len() > input.text.len() {
        let suffix=prefix[input.text.len()..].to_owned();
        input.insert(&suffix);
    }
    Some(format!("候補: {}", candidates.join("  ")))
}

#[derive(Default)]
pub(super) struct PromptRecall {
    pub(super) entries: VecDeque<String>,
    pub(super) position: Option<usize>,
    pub(super) draft: String,
    /// The text Ctrl+R searches for, kept while repeated Ctrl+R walks older matches.
    pub(super) query: Option<String>,
}
impl PromptRecall {
    /// Ctrl+R, as in Claude Code and shells: the newest earlier prompt containing the typed
    /// text (case ignored); again, the next older one. False when nothing older matches.
    pub(super) fn search(&mut self, input: &mut Input) -> bool {
        let walking = self.query.is_some() && self.position.is_some_and(|i| self.entries.get(i) == Some(&input.text));
        if !walking {
            self.query = Some(input.text.to_lowercase());
            self.draft = input.text.clone();
            self.position = None;
        }
        let query = self.query.clone().unwrap_or_default();
        let start = self.position.unwrap_or(self.entries.len());
        let Some(index) = (0..start).rev().find(|&i| self.entries[i] != input.text && self.entries[i].to_lowercase().contains(&query)) else { return false };
        self.position = Some(index);
        *input = Input::new(self.entries[index].clone());
        true
    }
    pub(super) fn remember(&mut self, text: &str) {
        if text.is_empty() || text.len() > 16384 { return; }
        if self.entries.back().is_none_or(|last| last != text) {
            if self.entries.len() == 100 { self.entries.pop_front(); }
            self.entries.push_back(text.to_owned());
        }
        self.position = None;
        self.draft.clear();
        self.query = None;
    }
    pub(super) fn up(&mut self, input: &mut Input) {
        if self.entries.is_empty() { return; }
        let index = match self.position {
            Some(0) => return,
            Some(index) => index-1,
            None => { self.draft = input.text.clone(); self.entries.len()-1 },
        };
        self.position = Some(index);
        *input = Input::new(self.entries[index].clone());
    }
    pub(super) fn down(&mut self, input: &mut Input) {
        let Some(index) = self.position else { return };
        if index+1 == self.entries.len() {
            *input = Input::new(std::mem::take(&mut self.draft));
            self.position = None;
        } else {
            self.position = Some(index+1);
            *input = Input::new(self.entries[index+1].clone());
        }
    }
    pub(super) fn reset_navigation(&mut self) { self.position = None; self.draft.clear(); self.query = None; }
    pub(super) fn navigate(&mut self, input: &mut Input, direction: i32, width: usize) {
        if self.position.is_some() || !input.vertical(direction, width) {
            if direction < 0 { self.up(input) } else { self.down(input) }
        }
    }
}

pub(super) fn composer_direction(code: KeyCode, modifiers: KeyModifiers) -> Option<i32> {
    match code {
        KeyCode::Up => Some(-1),
        KeyCode::Down => Some(1),
        KeyCode::Char('p') if modifiers.contains(KeyModifiers::CONTROL) => Some(-1),
        KeyCode::Char('n') if modifiers.contains(KeyModifiers::CONTROL) => Some(1),
        _ => None,
    }
}

/// Chat wrapping: continuation rows keep the line's indent (or the `◆ hrns  `
/// label width), and a break moves back to a space in the row's last third,
/// so words and `·`-separated items are not split mid-token.
pub(super) fn wrap_hanging(text: &str, width: usize) -> Vec<String> {
    if text.contains('\n') { return text.split('\n').flat_map(|line| wrap_hanging(line, width)).collect(); }
    let width = width.max(1);
    let indent = if text.starts_with("◆ hrns  ") { 8 } else { text.len() - text.trim_start_matches(' ').len() };
    let indent = if indent * 2 >= width { 0 } else { indent };
    let mut rows: Vec<String> = Vec::new();
    let mut line = String::new();
    let mut used = 0;
    for part in text.graphemes(true) {
        let cells = part.width();
        if used + cells > width && used > indent {
            let mut carry = String::new();
            if part != " "
                && let Some(at) = line.rfind(' ').filter(|&at| UnicodeWidthStr::width(&line[..at]) * 3 >= width * 2) {
                    carry = line[at + 1..].to_string();
                    line.truncate(at);
                }
            rows.push(std::mem::take(&mut line).trim_end().to_string());
            line = " ".repeat(indent);
            line.push_str(&carry);
            used = indent + UnicodeWidthStr::width(carry.as_str());
            if part == " " { continue; }
        }
        if cells > width { line.push('?'); used += 1; } else { line.push_str(part); used += cells; }
    }
    rows.push(line);
    rows
}
pub(super) fn wrap(text: &str, width: usize) -> Vec<String> {
    let width = width.max(1);
    let mut lines = Vec::new();
    let mut line = String::new();
    let mut used = 0;
    for part in text.graphemes(true) {
        if part == "\n" {
            lines.push(std::mem::take(&mut line));
            used = 0;
            continue;
        }
        let cells = part.width();
        if used + cells > width && !line.is_empty() {
            lines.push(std::mem::take(&mut line));
            used = 0;
        }
        if cells > width {
            line.push('?');
            used += 1;
        } else {
            line.push_str(part);
            used += cells;
        }
    }
    lines.push(line);
    lines
}
pub(super) fn composer_rows(input: &Input, width: u16, height: u16) -> usize {
    if width < 38 || height < 14 {return 1;}
    let max_rows=usize::from(height.saturating_sub(11)).clamp(3,8);
    wrap(&safe(&input.text),usize::from(width).saturating_sub(5).max(1))
        .len().clamp(1,max_rows)
}
pub(super) fn history_geometry(log: &VecDeque<LogLine>, input: &Input, width: u16, height: u16) -> (usize, usize) {
    let composer = composer_rows(input,width,height);
    let width = usize::from(width);
    let rows = if width < 38 || height < 14 {
        usize::from(height.saturating_sub(4))
    } else {
        usize::from(height).saturating_sub(composer+4)
    };
    let chat_width = width;
    let wrap_width = if width < 38 || height < 14 { width.max(1) } else { chat_width.saturating_sub(4) };
    let total = if width < 38 || height < 14 {
        log.iter().map(|entry|wrap(entry.display_text(),wrap_width).len()).sum()
    } else {chat_rows(log,wrap_width).len()};
    (rows, total.saturating_sub(rows))
}
pub(super) fn preserve_history_scroll(scroll: usize, old_limit: usize, new_limit: usize) -> usize {
    if scroll == 0 { return 0; }
    if new_limit >= old_limit {
        scroll.saturating_add(new_limit-old_limit).min(new_limit)
    } else {
        scroll.saturating_sub(old_limit-new_limit).min(new_limit)
    }
}

pub(super) fn exits_tui(text:&str)->bool {let text=text.trim();text.eq_ignore_ascii_case("exit") || matches!(text,"/quit"|"/exit")}

/// While a list is open, Ctrl+C closes it like Esc instead of quitting, and
/// j/k move the selection in lists that take no typed text.
pub(super) fn picker_key(event: Event, overlay: bool, picker: bool) -> Event {
    let Event::Key(mut key) = event else { return event };
    if overlay && key.code == KeyCode::Char('c') && key.modifiers.contains(KeyModifiers::CONTROL) {
        key.code = KeyCode::Esc;
        key.modifiers = KeyModifiers::NONE;
    } else if picker && key.modifiers.difference(KeyModifiers::SHIFT).is_empty() {
        match key.code {
            KeyCode::Char('j') => key.code = KeyCode::Down,
            KeyCode::Char('k') => key.code = KeyCode::Up,
            _ => {}
        }
    }
    Event::Key(key)
}

/// The text with each `[貼り付け #N: L 行]` replaced by the paste it stands for, in one left-to-right
/// pass: a paste's own text is never searched again, and each paste is put back once.
pub(super) fn expand_pastes(text: &str, pastes: &[String]) -> String {
    let mut out=String::new();
    let mut used=vec![false;pastes.len()];
    let mut rest=text;
    while let Some(at)=rest.find("[貼り付け #") {
        out.push_str(&rest[..at]);
        let candidate=&rest[at..];
        let found=pastes.iter().enumerate().find(|(index,paste)| !used[*index]
            && candidate.starts_with(&format!("[貼り付け #{}: {} 行]",index+1,paste.lines().count())));
        match found {
            Some((index,paste)) => {
                let label=format!("[貼り付け #{}: {} 行]",index+1,paste.lines().count());
                out.push_str(paste);
                used[index]=true;
                rest=&candidate[label.len()..];
            }
            None => { out.push_str("[貼り付け #"); rest=&candidate["[貼り付け #".len()..]; }
        }
    }
    out.push_str(rest);
    out
}

#[cfg(test)]
#[test]
fn ctrl_r_walks_older_prompts_that_contain_the_text() {
    let mut recall = PromptRecall::default();
    for text in ["fix the build", "write docs", "Fix tests", "deploy"] { recall.remember(text); }
    let mut input = Input::new("fix".into());
    assert!(recall.search(&mut input));
    assert_eq!(input.text, "Fix tests");
    assert!(recall.search(&mut input));
    assert_eq!(input.text, "fix the build");
    assert!(!recall.search(&mut input));
    assert_eq!(input.text, "fix the build");
}
