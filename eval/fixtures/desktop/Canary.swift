import AppKit

// Passive on a person's Mac. Only the disposable L3 guest uses --front.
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
func countEvent(_ e: NSEvent) {
    guard let pid = e.cgEvent?.getIntegerValueField(.eventSourceUnixProcessID), pid != 0, pid != me else { return }
    synthetic["\(e.type.rawValue)", default: 0] += 1
    // Name the poster so an unrelated app is not mistaken for hrns.
    let name = NSRunningApplication(processIdentifier: pid_t(pid))?.bundleIdentifier
        ?? "pid \(pid)"
    posters[name, default: 0] += 1
}
let monitor = NSEvent.addGlobalMonitorForEvents(matching: mask, handler: countEvent)
if checkAccess && monitor == nil { exit(23) }
let standIn = CommandLine.arguments.contains("--front")
let application = NSApplication.shared
var window: NSWindow?
if standIn {
    guard checkAccess else { exit(24) }
    application.setActivationPolicy(.regular)
    window = NSWindow(contentRect: NSRect(x: 20, y: 30, width: 220, height: 60),
                      styleMask: [.titled], backing: .buffered, defer: false)
    window?.title = "Bench Canary"
    // The global monitor excludes events delivered to the canary itself.
    guard NSEvent.addLocalMonitorForEvents(matching: mask, handler: { event in
        countEvent(event)
        return event
    }) != nil else { exit(23) }
    application.finishLaunching()
    window?.makeKeyAndOrderFront(nil)
    application.activate(ignoringOtherApps: true)
    let deadline = Date().addingTimeInterval(5)
    while !application.isActive || window?.isKeyWindow != true ||
            NSWorkspace.shared.frontmostApplication?.processIdentifier != pid_t(me) {
        if Date() > deadline { exit(24) }
        RunLoop.main.run(until: Date().addingTimeInterval(0.02))
    }
}
let pointer = NSEvent.mouseLocation
var pointerMoved = false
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
    if standIn {
        pointerMoved = pointerMoved || NSEvent.mouseLocation != pointer
        if !application.isActive || window?.isKeyWindow != true {
            if fronts.last != "canary inactive" { fronts.append("canary inactive") }
        }
    }
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("finish").path) {
        var state: [String: Any] = ["synthetic_events": synthetic.values.reduce(0, +), "synthetic_by_type": synthetic, "posters": posters,
            "pasteboard_changed": pasteChanged, "front_at_start": frontStart, "front_apps": fronts,
            "front_at_end": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1]
        if standIn {
            state["pointer_moved"] = pointerMoved
            state["stand_in"] = Bundle.main.bundleIdentifier ?? ""
            state["stand_in_pid"] = me
        }
        let data = try! JSONSerialization.data(withJSONObject: state)
        try! data.write(to: directory.appendingPathComponent("canary.json"), options: .atomic)
        exit(0)
    }
}
if !standIn { application.setActivationPolicy(.prohibited) }
NSApplication.shared.run()
