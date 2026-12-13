-- hrns-plugin: adds
-- Parent-selected guidance for work in a shared checkout.
hrns.prompt {
  id = "focused_checks",
  text = "Check existing changes before editing. Format only the files you intend to change. If formatting touches another file, undo only your formatting and preserve its earlier edits. When several checks are required, run them separately or chain them with && so an earlier failure stays visible."
}
