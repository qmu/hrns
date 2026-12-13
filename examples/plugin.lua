assert(hrns.api_version == 1, "unsupported hrns API")

hrns.tool {
  name = "project_check",
  description = "Run this project's Rust checks.",
  parameters = hrns.object({}),
  run = function()
    return host.exec({ "cargo", "check", "--locked" }, 60)
  end,
}

hrns.on("before_tool", function(event)
  if event.name == "write" and event.arguments.path == "Cargo.lock" then
    return false
  end
end)
