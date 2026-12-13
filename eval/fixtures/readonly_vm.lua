-- Operator-selected capability description for the development VM executor.
-- Rust and the external executor enforce the actual permissions.
local tool = assert(hrns.tools.exec, "readonly VM profile requires --allow-exec")
hrns.tools.git_diff = nil -- This executor accepts Node only.
tool.description = "Run Node.js argv in an offline VM with a read-only /workspace. Only node (or /usr/local/bin/node) is supported; no shell. Use write/edit tools to change files. Fixed 10-second timeout; bounded output."
tool.parameters.properties.timeout_secs = { type = "integer", enum = hrns.array({ 10 }) }
