//! Alternate-screen guard.
use super::*;

pub(super) struct Screen;
impl Screen {
    pub(super) fn enter() -> Result<Self> {
        terminal::enable_raw_mode()?;
        if let Err(e) = execute!(
            io::stdout(),
            EnterAlternateScreen,
            event::EnableBracketedPaste,
            // Wheel and clicks only (no ?1002/?1003 motion tracking): idle mouse
            // movement wakes nothing, and Shift/Option-drag keeps native selection.
            crossterm::style::Print("\x1b[?1000h\x1b[?1006h")
        ) {
            let _ = terminal::disable_raw_mode();
            return Err(e.into());
        }
        crate::terminal_frame::invalidate();
        Ok(Self)
    }
}
impl Drop for Screen {
    fn drop(&mut self) {
        let _ = execute!(
            io::stdout(),
            event::DisableBracketedPaste,
            crossterm::style::Print("\x1b[?1006l\x1b[?1000l"),
            LeaveAlternateScreen,
            cursor::Show
        );
        let _ = terminal::disable_raw_mode();
    }
}
