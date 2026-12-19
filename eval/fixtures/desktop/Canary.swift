import AppKit

// Passive on a person's Mac. Only the disposable guest uses --front.
// It counts synthetic input events (source pid not 0, i.e. posted by some process) seen
// session-wide, and pasteboard changes. Hardware input from the person has source pid 0.
// Events posted only to one process (CGEventPostToPid) are not session-wide and are not seen.
let root = URL(fileURLWithPath: CommandLine.arguments[1])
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
let parent = getppid()
let application = NSApplication.shared
var window: NSWindow?
if standIn {
    let guest = Bundle.main.bundleURL.deletingLastPathComponent().path
    guard checkAccess, getuid() == 501,
          guest.range(of: #"^/Users/admin/bench/hrns-trial-[0-9]+-[0-9]+-[0-9]+$"#,
                      options: .regularExpression) != nil else { exit(24) }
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
}
var trial: URL?
var pending: URL?
var deadline = Date.distantPast
var pointer = NSEvent.mouseLocation
var pointerMoved = false
var frontStart: pid_t = -1
var fronts: [String] = []
NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { n in
    guard trial != nil else { return }
    let app = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication
    fronts.append(app?.bundleIdentifier ?? "pid \(app?.processIdentifier ?? -1)")
}

func holdsFront() -> Bool {
    application.isActive && window?.isKeyWindow == true &&
        NSWorkspace.shared.frontmostApplication?.processIdentifier == pid_t(me)
}

func arm(_ directory: URL) {
    if standIn {
        synthetic.removeAll()
        posters.removeAll()
        paste = NSPasteboard.general.changeCount
        pasteChanged = false
        pointer = NSEvent.mouseLocation
        pointerMoved = false
    }
    let front = NSWorkspace.shared.frontmostApplication
    frontStart = front?.processIdentifier ?? -1
    fronts = [front?.bundleIdentifier ?? "none"]
    trial = directory
    let receipt = checkAccess ? Data("checked".utf8) : Data()
    do {
        try receipt.write(to: directory.appendingPathComponent("armed"), options: .atomic)
    } catch {
        trial = nil
        if !standIn { exit(25) }
    }
}

if !standIn { arm(root) }
Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { _ in
    if standIn && getppid() != parent { exit(0) }
    guard let directory = trial else {
        if let next = pending {
            if holdsFront() {
                pending = nil
                arm(next)
            } else if Date() >= deadline {
                pending = nil
                try? Data("inactive".utf8).write(to: next.appendingPathComponent("armed"), options: .atomic)
            }
            return
        }
        let request = root.appendingPathComponent("arm")
        guard let name = try? String(contentsOf: request, encoding: .utf8),
              name.range(of: #"^hrns_bench_[a-z0-9_]+$"#, options: .regularExpression) != nil,
              (try? FileManager.default.removeItem(at: request)) != nil
        else { return }
        pending = root.appendingPathComponent(name)
        deadline = Date().addingTimeInterval(5)
        // Only reacquire the front between measurements. A loss of focus
        // during a trial must remain visible in that trial's receipt.
        if !holdsFront() {
            window?.makeKeyAndOrderFront(nil)
            application.activate(ignoringOtherApps: true)
        }
        return
    }
    if standIn && !FileManager.default.fileExists(atPath: directory.path) {
        // A timed-out trial was discarded by the driver.
        trial = nil
        return
    }
    pasteChanged = pasteChanged || NSPasteboard.general.changeCount != paste
    if standIn {
        pointerMoved = pointerMoved || NSEvent.mouseLocation != pointer
        if !holdsFront() {
            if fronts.last != "canary inactive" { fronts.append("canary inactive") }
        }
    }
    if FileManager.default.fileExists(atPath: directory.appendingPathComponent("finish").path) {
        let pasteAfter = NSPasteboard.general.changeCount
        var state: [String: Any] = ["synthetic_events": synthetic.values.reduce(0, +), "synthetic_by_type": synthetic, "posters": posters,
            "pasteboard_before": paste, "pasteboard_after": pasteAfter,
            "pasteboard_changed": pasteChanged || pasteAfter != paste, "front_at_start": frontStart, "front_apps": fronts,
            "front_at_end": NSWorkspace.shared.frontmostApplication?.processIdentifier ?? -1]
        if standIn {
            state["pointer_moved"] = pointerMoved
            state["stand_in"] = Bundle.main.bundleIdentifier ?? ""
            state["stand_in_pid"] = me
        }
        let data = try! JSONSerialization.data(withJSONObject: state)
        try! data.write(to: directory.appendingPathComponent("canary.json"), options: .atomic)
        if !standIn { exit(0) }
        trial = nil
    }
}
if !standIn { application.setActivationPolicy(.prohibited) }
NSApplication.shared.run()
