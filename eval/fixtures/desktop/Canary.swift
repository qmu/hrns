import AppKit

// Background coexistence canary. It never takes the front: a person may be using the Mac.
// It counts synthetic input events (source pid not 0, i.e. posted by some process) seen
// session-wide, and pasteboard changes. Hardware input from the person has source pid 0.
// Events posted only to one process (CGEventPostToPid) are not session-wide and are not seen.
let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let me = Int64(ProcessInfo.processInfo.processIdentifier)
var synthetic: [String: Int] = [:]
var posters: [String: Int] = [:]
var paste = NSPasteboard.general.changeCount
var pasteChanged = false
let mask: NSEvent.EventTypeMask = [.keyDown, .keyUp, .flagsChanged, .scrollWheel,
    .leftMouseDown, .leftMouseUp, .rightMouseDown, .rightMouseUp, .otherMouseDown,
    .otherMouseUp, .leftMouseDragged, .rightMouseDragged, .otherMouseDragged, .mouseMoved]
let checkAccess = CommandLine.arguments.contains("--check-access")
if checkAccess {
    guard AXIsProcessTrusted() else { exit(21) }
    guard CGPreflightListenEventAccess() else { exit(22) }
}
let monitor = NSEvent.addGlobalMonitorForEvents(matching: mask) { e in
    guard let pid = e.cgEvent?.getIntegerValueField(.eventSourceUnixProcessID), pid != 0, pid != me else { return }
    synthetic["\(e.type.rawValue)", default: 0] += 1
    // Name the poster so an unrelated app is not mistaken for hrns.
    let name = NSRunningApplication(processIdentifier: pid_t(pid))?.bundleIdentifier
        ?? "pid \(pid)"
    posters[name, default: 0] += 1
}
if checkAccess && monitor == nil { exit(23) }
let frontStart = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1
let frontStartName = NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "none"
var fronts: [String] = [frontStartName]
NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { n in
    let app = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
    fronts.append(app?.bundleIdentifier ?? "pid \(app?.processIdentifier ?? -1)")
}
let receipt = checkAccess ? Data("checked".utf8) : Data()
try! receipt.write(to: directory.appendingPathComponent("armed"), options: .atomic)
Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
    pasteChanged = pasteChanged || NSPasteboard.general.changeCount != paste
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("finish").path) {
        let state: [String: Any] = ["synthetic_events": synthetic.values.reduce(0, +), "synthetic_by_type": synthetic, "posters": posters,
            "pasteboard_changed": pasteChanged, "front_at_start": frontStart, "front_apps": fronts,
            "front_at_end": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1]
        let data = try! JSONSerialization.data(withJSONObject: state)
        try! data.write(to: directory.appendingPathComponent("canary.json"), options: .atomic)
        exit(0)
    }
}
NSApplication.shared.setActivationPolicy(.prohibited)
NSApplication.shared.run()
