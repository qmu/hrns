//! Flicker-free frame output for Full's TUI. The painter writes a whole frame
//! (cursor moves, colors, text) into a `Frame`; on drop the frame is laid out
//! on a cell grid and only rows that differ from the previous frame are sent,
//! inside one synchronized update. Unchanged frames send nothing. This replaces
//! clearing the whole screen every frame, which flickers on terminals without
//! synchronized-output support (Codex/ratatui, opencode and Pi all diff).
use std::io::{self, Write};
use std::sync::Mutex;
use unicode_segmentation::UnicodeSegmentation;
use unicode_width::UnicodeWidthStr;

pub(crate) fn safe(text: &str) -> String {
    text.chars()
        .filter(|c| !c.is_control() || *c == '\n' || *c == '\t')
        .collect::<String>()
        .replace('\t', "    ")
}

pub(crate) fn clip(text: &str, width: usize) -> String {
    let mut used = 0;
    text.graphemes(true)
        .take_while(|part| {
            used += part.width();
            used <= width
        })
        .collect()
}

#[derive(Clone, PartialEq)]
struct Cell {
    text: String, // empty = continuation of a wide character
    style: String,
}

struct Shown {
    size: (u16, u16),
    rows: Vec<String>,
    cursor: Option<(u16, u16)>,
}

static SHOWN: Mutex<Option<Shown>> = Mutex::new(None);

/// Forget what is on screen (after entering the alternate screen, a resize or
/// anything else that drew outside `Frame`), so the next frame is full.
pub fn invalidate() {
    if let Ok(mut shown) = SHOWN.lock() {
        *shown = None;
    }
}

pub struct Frame {
    size: (u16, u16),
    bytes: Vec<u8>,
}

impl Frame {
    pub fn new(width: u16, height: u16) -> Self {
        Self { size: (width, height), bytes: Vec::with_capacity(16 * 1024) }
    }
}

impl Write for Frame {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        self.bytes.extend_from_slice(buf);
        Ok(buf.len())
    }
    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

impl Drop for Frame {
    fn drop(&mut self) {
        let _ = present(self.size, &self.bytes);
    }
}

struct Grid {
    width: usize,
    cells: Vec<Vec<Cell>>,
    row: usize,
    col: usize,
    style: String,
    cursor_visible: bool,
}

impl Grid {
    fn new(width: u16, height: u16) -> Self {
        let blank = Cell { text: " ".into(), style: String::new() };
        Self {
            width: width.into(),
            cells: vec![vec![blank; width.into()]; height.into()],
            row: 0,
            col: 0,
            style: String::new(),
            cursor_visible: true,
        }
    }
    fn clear(&mut self) {
        for row in &mut self.cells {
            for cell in row {
                *cell = Cell { text: " ".into(), style: String::new() };
            }
        }
    }
    fn put(&mut self, glyph: &str) {
        match glyph {
            "\r" => { self.col = 0; return; }
            "\n" => { self.row += 1; return; }
            "\r\n" => { self.col = 0; self.row += 1; return; }
            _ => {}
        }
        let width = glyph.width();
        let start = self.col;
        self.col = start.saturating_add(width);
        let Some(row) = self.cells.get_mut(self.row) else { return; };
        if self.col > row.len() { return; }
        if width == 0 {
            if let Some(base) = row[..start].iter_mut().rev().find(|cell| !cell.text.is_empty()) {
                base.text.push_str(glyph);
            }
            return;
        }
        Self::clear_overhang(row, start, self.col);
        row[start] = Cell { text: glyph.to_owned(), style: self.style.clone() };
        for cell in &mut row[start + 1..self.col] {
            cell.text.clear();
            cell.style.clone_from(&self.style);
        }
    }
    fn clear_overhang(row: &mut [Cell], start: usize, end: usize) {
        // Blanking either end of an old wide glyph releases every cell it occupied.
        let mut left = start;
        while left > 0 && row[left].text.is_empty() {
            left -= 1;
        }
        for cell in &mut row[left..start] {
            cell.text = " ".into();
        }
        for cell in row[end..].iter_mut().take_while(|cell| cell.text.is_empty()) {
            cell.text = " ".into();
        }
    }
    fn csi(&mut self, params: &str, last: char) {
        let numbers: Vec<usize> = params.split(';').map(|p| p.parse().unwrap_or(0)).collect();
        let n = |i: usize, d: usize| numbers.get(i).copied().filter(|&v| v > 0).unwrap_or(d);
        match last {
            'H' | 'f' => {
                self.row = n(0, 1) - 1;
                self.col = n(1, 1) - 1;
            }
            'G' => self.col = n(0, 1) - 1,
            'A' => self.row = self.row.saturating_sub(n(0, 1)),
            'B' => self.row += n(0, 1),
            'C' => self.col += n(0, 1),
            'D' => self.col = self.col.saturating_sub(n(0, 1)),
            'J' if params == "2" || params == "3" => self.clear(),
            'K' => {
                let from = if params == "1" || params == "2" { 0 } else { self.col };
                let to = if params == "1" { self.col + 1 } else { self.width };
                let to = to.min(self.width);
                if from < to && let Some(row) = self.cells.get_mut(self.row) {
                    Self::clear_overhang(row, from, to);
                    for cell in &mut row[from..to] {
                        *cell = Cell { text: " ".into(), style: self.style.clone() };
                    }
                }
            }
            'm' => {
                if params.is_empty() || params == "0" {
                    self.style.clear();
                } else {
                    let sequence = format!("\x1b[{params}m");
                    if !self.style.ends_with(&sequence) {
                        self.style.push_str(&sequence);
                    }
                }
            }
            'h' if params == "?25" => self.cursor_visible = true,
            'l' if params == "?25" => self.cursor_visible = false,
            _ => {}
        }
    }
    fn feed(&mut self, bytes: &[u8]) {
        let text = String::from_utf8_lossy(bytes);
        let mut chars = text.chars();
        while !chars.as_str().is_empty() {
            let remaining = chars.as_str();
            let plain = remaining.split('\x1b').next().unwrap_or_default();
            if !plain.is_empty() {
                for glyph in plain.graphemes(true) {
                    self.put(glyph);
                }
                chars = remaining[plain.len()..].chars();
                continue;
            }
            chars.next(); // ESC
            match chars.next() {
                Some('[') => {
                    let mut params = String::new();
                    for c in chars.by_ref() {
                        if ('\x40'..='\x7e').contains(&c) {
                            self.csi(&params, c);
                            break;
                        }
                        params.push(c);
                    }
                }
                Some(']') => {
                    // OSC: skip to BEL or ST.
                    while let Some(c) = chars.next() {
                        if c == '\x1b' && chars.as_str().starts_with('\\') {
                            chars.next();
                            break;
                        }
                        if c == '\x07' {
                            break;
                        }
                    }
                }
                _ => {}
            }
        }
    }
    fn rows(&self) -> Vec<String> {
        self.cells
            .iter()
            .map(|row| {
                let mut line = String::new();
                let mut style = String::new();
                for cell in row {
                    if cell.text.is_empty() {
                        continue;
                    }
                    if cell.style != style {
                        line.push_str("\x1b[0m");
                        line.push_str(&cell.style);
                        style = cell.style.clone();
                    }
                    line.push_str(&cell.text);
                }
                line.push_str("\x1b[0m");
                line
            })
            .collect()
    }
}

fn present(size: (u16, u16), bytes: &[u8]) -> io::Result<()> {
    let mut grid = Grid::new(size.0, size.1);
    grid.feed(bytes);
    let rows = grid.rows();
    let cursor = grid.cursor_visible.then_some((grid.col as u16, grid.row as u16));
    let mut shown = SHOWN.lock().unwrap_or_else(|e| e.into_inner());
    let full = shown.as_ref().is_none_or(|s| s.size != size);
    let mut out = Vec::new();
    for (y, row) in rows.iter().enumerate() {
        if full || shown.as_ref().is_some_and(|s| s.rows.get(y) != Some(row)) {
            // Rows are full width, so rewriting one replaces it entirely.
            write!(out, "\x1b[{};1H{row}", y + 1)?;
        }
    }
    let cursor_changed = shown.as_ref().is_none_or(|s| s.cursor != cursor);
    if out.is_empty() && !cursor_changed {
        return Ok(());
    }
    let mut stdout = io::stdout().lock();
    stdout.write_all(b"\x1b[?2026h\x1b[?25l")?;
    if full {
        stdout.write_all(b"\x1b[0m\x1b[2J")?;
    }
    stdout.write_all(&out)?;
    if let Some((x, y)) = cursor {
        write!(stdout, "\x1b[{};{}H\x1b[?25h", y + 1, x + 1)?;
    }
    stdout.write_all(b"\x1b[?2026l")?;
    stdout.flush()?;
    *shown = Some(Shown { size, rows, cursor });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn grid_places_text_colors_and_wide_characters() {
        let mut grid = Grid::new(6, 2);
        grid.feed("\x1b[2J\x1b[1;2H\x1b[38;5;2mab\x1b[0m\x1b[2;1H日x".as_bytes());
        let rows = grid.rows();
        assert_eq!(rows[0], " \x1b[0m\x1b[38;5;2mab\x1b[0m   \x1b[0m");
        assert_eq!(rows[1], "日x   \x1b[0m");
        assert!(grid.cursor_visible);
    }

    #[test]
    fn combining_dakuten_stays_with_wide_kana_on_overwrite() {
        let mut grid = Grid::new(4, 1);
        grid.feed("は\u{3099}a".as_bytes());
        assert_eq!(grid.rows()[0], "は\u{3099}a \x1b[0m");
        grid.feed(b"\x1b[1;2Hx");
        assert_eq!(grid.rows()[0], " xa \x1b[0m");
    }

    #[test]
    fn joined_emoji_leave_room_for_the_next_printable_cell() {
        for emoji in ["👩‍💻", "🇯🇵", "👍🏽", "❤️"] {
            let mut grid = Grid::new(3, 1);
            grid.feed(format!("{emoji}x").as_bytes());
            assert_eq!(grid.rows()[0], format!("{emoji}x\x1b[0m"));
        }
    }

    #[test]
    fn overlapping_wide_glyph_releases_the_previous_trailing_cell() {
        let mut grid = Grid::new(5, 1);
        grid.feed("a日本\x1b[1;1H海".as_bytes());
        assert_eq!(grid.rows()[0], "海 本\x1b[0m");
    }

    #[test]
    fn partial_line_erase_clears_both_cells_of_a_wide_glyph() {
        for (command, expected) in [("\x1b[1;2H\x1b[K", "    "), ("\x1b[1;1H\x1b[1K", "  xy")] {
            let mut grid = Grid::new(4, 1);
            grid.feed("海xy".as_bytes());
            grid.feed(command.as_bytes());
            assert_eq!(grid.rows()[0], format!("{expected}\x1b[0m"));
        }
    }

    #[test]
    fn repainting_in_the_same_color_does_not_duplicate_terminal_output() {
        let mut grid = Grid::new(3, 1);
        grid.feed(b"\x1b[38;5;7ma\x1b[38;5;7mb\x1b[38;5;7mc");
        assert_eq!(grid.rows()[0], "\x1b[0m\x1b[38;5;7mabc\x1b[0m");
    }

    #[test]
    fn text_past_the_edge_is_clipped_and_cursor_visibility_tracked() {
        let mut grid = Grid::new(3, 1);
        grid.feed("\x1b[?25labcdef".as_bytes());
        assert_eq!(grid.rows()[0], "abc\x1b[0m");
        assert!(!grid.cursor_visible);
    }
}
