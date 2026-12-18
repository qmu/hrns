import Foundation

// LaunchServices can start us in /. Keep the signed app alive as the
// responsible process and run Python next to the staged fixtures.
let directory = Bundle.main.bundleURL.deletingLastPathComponent()
func output(_ name: String) throws -> FileHandle {
    let url = directory.appendingPathComponent(name)
    try Data().write(to: url, options: .withoutOverwriting)
    return try FileHandle(forWritingTo: url)
}

let args = CommandLine.arguments.dropFirst()
guard let executable = args.first else { exit(64) }
do {
    let child = Process()
    child.executableURL = URL(fileURLWithPath: executable)
    child.arguments = Array(args.dropFirst())
    child.currentDirectoryURL = directory
    child.standardInput = FileHandle.nullDevice
    child.standardOutput = try output("runner.stdout")
    let errors = try output("runner.stderr")
    child.standardError = errors
    let code: Int32
    do {
        try child.run()
        child.waitUntilExit()
        code = child.terminationStatus + (child.terminationReason == .exit ? 0 : 128)
    } catch {
        errors.write(Data("BenchRunner could not launch the command\n".utf8))
        code = 127
    }
    try Data("\(code)\n".utf8).write(to: directory.appendingPathComponent("runner.exit"), options: .atomic)
    exit(code)
} catch {
    exit(74)
}
