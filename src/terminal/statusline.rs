//! The status line, drawn by Lua: the built-in default or `~/.config/hrns/statusline.lua`.
use super::*;
use mlua::{HookTriggers, Lua, LuaSerdeExt, StdLib, VmState};
use std::cell::{Cell, RefCell};
use std::rc::Rc;

const DEFAULT: &str = include_str!("../../lua/statusline.lua");
const SOURCE_LIMIT: u64 = 16384;
const INSTRUCTIONS: usize = 200_000;

struct Script { lua: Lua, function: mlua::Function, count: Rc<Cell<usize>> }

impl Script {
    fn load(source: &str) -> Result<Self> {
        let lua = Lua::new_with(StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8, mlua::LuaOptions::default())?;
        lua.set_memory_limit(4 * 1024 * 1024)?;
        let count = Rc::new(Cell::new(0usize));
        let counter = count.clone();
        lua.set_hook(HookTriggers::new().every_nth_instruction(1000), move |_, _| {
            counter.set(counter.get() + 1000);
            if counter.get() > INSTRUCTIONS { return Err(mlua::Error::RuntimeError("status line instruction limit".into())); }
            Ok(VmState::Continue)
        })?;
        lua.globals().set("display_width", lua.create_function(|_, text: String| Ok(UnicodeWidthStr::width(text.as_str())))?)?;
        let function = lua.load(source).set_name("statusline").set_mode(mlua::chunk::ChunkMode::Text).eval()?;
        Ok(Self { lua, function, count })
    }
    fn render(&self, fields: &Value) -> Result<Vec<Segment>> {
        self.count.set(0);
        // A missing value must read as nil in Lua, not as a truthy null sentinel.
        let absent = mlua::serde::SerializeOptions::new().serialize_none_to_null(false).serialize_unit_to_null(false);
        segments(self.function.call::<mlua::Value>(self.lua.to_value_with(fields, absent)?)?)
    }
}

/// A run of status text in one colour.
pub(super) type Segment = (String, Color);

fn color(name: &str) -> Result<Color> {
    Ok(match name {
        "red" => Color::Red, "green" => Color::Green, "yellow" => Color::Yellow, "blue" => Color::Blue,
        "magenta" => Color::Magenta, "cyan" => Color::Cyan, "white" => Color::White,
        "grey" => Color::Grey, "dim" => Color::DarkGrey,
        _ => crate::bail!("unknown status line colour {name}"),
    })
}

/// A script returns a string, or a list of strings and `{text, color}` tables.
fn segments(value: mlua::Value) -> Result<Vec<Segment>> {
    let plain = |text: mlua::LuaString| -> Result<Segment> { Ok((text.to_str()?.replace('\n', " "), Color::White)) };
    match value {
        mlua::Value::String(text) => Ok(vec![plain(text)?]),
        mlua::Value::Table(list) if list.raw_len() > 0 => list.sequence_values::<mlua::Value>().map(|item| match item? {
            mlua::Value::String(text) => plain(text),
            mlua::Value::Table(part) => {
                let (text, _) = plain(part.get("text")?)?;
                let name: Option<String> = part.get("color")?;
                Ok((text, name.map_or(Ok(Color::White), |name| color(&name))?))
            }
            _ => crate::bail!("status line items are strings or tables"),
        }).collect(),
        _ => crate::bail!("status line must return text"),
    }
}

/// The branch checked out at or above `root`, read from git's HEAD file.
pub(super) fn branch(root: &Path) -> Option<String> {
    let dot_git = root.ancestors().map(|dir| dir.join(".git")).find(|path| path.exists())?;
    let head = if dot_git.is_file() {
        let pointer = std::fs::read_to_string(&dot_git).ok()?;
        dot_git.parent()?.join(pointer.strip_prefix("gitdir:")?.trim()).join("HEAD")
    } else { dot_git.join("HEAD") };
    let head = std::fs::read_to_string(head).ok()?;
    match head.trim().strip_prefix("ref: refs/heads/") {
        Some(name) => Some(name.to_string()),
        None => head.get(..7).map(str::to_string),
    }
}

struct Lines { custom: Option<Script>, fallback: Script, failed: bool }

fn custom_source() -> Result<Option<String>> {
    let Some(home) = std::env::var_os("HOME") else { return Ok(None) };
    let path = PathBuf::from(home).join(".config/hrns/statusline.lua");
    let metadata = match std::fs::metadata(&path) {
        Ok(metadata) => metadata,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(error.into()),
    };
    if metadata.len() > SOURCE_LIMIT { crate::bail!("statusline.lua exceeds {SOURCE_LIMIT} bytes"); }
    Ok(Some(std::fs::read_to_string(path)?))
}

thread_local! { static LINES: RefCell<Option<Lines>> = const { RefCell::new(None) }; }

/// The rendered line, and whether a custom script failed and the default took over.
pub(super) fn status_line(fields: &Value) -> (Vec<Segment>, bool) {
    LINES.with_borrow_mut(|lines| {
        let lines = lines.get_or_insert_with(|| {
            let custom = custom_source().and_then(|source| source.map(|source| Script::load(&source)).transpose());
            let failed = custom.is_err();
            Lines { custom: custom.ok().flatten(), failed,
                fallback: Script::load(DEFAULT).expect("built-in status line loads") }
        });
        if let Some(script) = &lines.custom {
            match script.render(fields) {
                Ok(line) => return (line, false),
                Err(_) => { lines.custom = None; lines.failed = true; }
            }
        }
        (lines.fallback.render(fields).unwrap_or_default(), lines.failed)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    fn fields(root: &str, width: usize) -> Value {
        json!({"symbol":"⏸","running":false,"status":"待機","root":root,"session":"main","model":"m","effort":"low",
            "context_remaining":90,"weekly_remaining":null,"width":width})
    }
    fn text(script: &Script, fields: &Value) -> String {
        script.render(fields).unwrap().into_iter().map(|part| part.0).collect()
    }
    #[test]
    fn scripts_choose_colours_and_reject_unknown_ones() {
        let parts = Script::load("return function() return {'a', {text='b', color='green'}} end").unwrap().render(&json!({})).unwrap();
        assert_eq!(parts, vec![("a".to_string(), Color::White), ("b".to_string(), Color::Green)]);
        assert_eq!(Script::load("return function() return 'x' end").unwrap().render(&json!({})).unwrap()[0].1, Color::White);
        assert!(Script::load("return function() return {{text='b', color='pink'}} end").unwrap().render(&json!({})).is_err());
    }
    #[test]
    fn default_colours_meters_by_what_remains_and_gives_up_branch_first() {
        let script = Script::load(DEFAULT).unwrap();
        let mut low = fields("~/a", 80);
        low["context_remaining"] = json!(10);
        low["weekly_remaining"] = json!(30);
        let parts = script.render(&low).unwrap();
        assert!(parts.contains(&("10% left".to_string(), Color::Red)) && parts.contains(&("30% left".to_string(), Color::Yellow)));
        low["branch"] = json!("main");
        assert!(text(&script, &low).contains("~/a (main) |"));
        low["width"] = json!(27);
        assert!(!text(&script, &low).contains("main"));
    }
    #[test]
    fn default_keeps_meters_and_shortens_the_path() {
        let script = Script::load(DEFAULT).unwrap();
        assert_eq!(text(&script, &fields("~/a", 80)), "m low | ~/a | C:90% left W:--");
        let mut bare = fields("~/a", 80);
        bare["effort"] = Value::Null;
        bare["context_remaining"] = Value::Null;
        assert_eq!(text(&script, &bare), "m | ~/a | C:-- W:--");
        let line = text(&script, &fields("~/日本語/long/path/segment", 34));
        assert!(line.starts_with("m low | ") && line.ends_with("| C:90% left W:--") && line.contains('…'), "{line}");
        assert!(UnicodeWidthStr::width(line.as_str()) <= 34, "{line}");
    }
    #[test]
    fn default_displays_connection_before_model_even_at_narrow_width() {
        let script = Script::load(DEFAULT).unwrap();
        let mut input = fields("~/project", 42);
        input["provider"] = json!("OpenAI");
        input["account_label"] = json!("work@example.org");
        input["model"] = json!("gpt-6.2-sol");
        let line = text(&script, &input);
        assert!(line.starts_with("work@example.") && !line.contains("OpenAI"), "{line}");
        assert!(line.ends_with(" · gpt-6.2-sol low"), "{line}");
        input["width"] = json!(100);
        assert!(text(&script, &input).starts_with("OpenAI · work@example.org · gpt-6.2-sol low | "));
    }
    #[test]
    fn scripts_are_sandboxed_and_bounded() {
        assert!(Script::load("return function() return os.getenv('HOME') end").unwrap().render(&json!({})).is_err());
        assert!(Script::load("return function() return io.open('x') end").unwrap().render(&json!({})).is_err());
        assert!(Script::load("return function() while true do end end").unwrap().render(&json!({})).is_err());
        assert!(Script::load("return function() return {} end").unwrap().render(&json!({})).is_err());
    }
}
