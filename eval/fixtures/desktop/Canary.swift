import AppKit

// Separate process and bundle. Never log event contents or post global input.
let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let app = NSApplication.shared
final class CanaryWindow: NSWindow {
    var armed = false
    var lostFocus = false
    var moved = false
    var pasteChanged = false
    var missed = false
    var inputs = 0
    var sent = 0
    var received = 0
    var start = NSPoint.zero
    var paste = 0
    var lastProbe = 0.0
    var finished = false

    var inFront: Bool {
        isKeyWindow && NSApp.isActive &&
            NSWorkspace.shared.frontmostApplication?.processIdentifier == ProcessInfo.processInfo.processIdentifier
    }

    override func resignKey() {
        if armed { lostFocus = true }
        super.resignKey()
    }

    func monitor() {
        let mask: NSEvent.EventTypeMask = [.keyDown, .keyUp, .flagsChanged, .scrollWheel,
            .leftMouseDown, .leftMouseUp, .rightMouseDown, .rightMouseUp, .otherMouseDown,
            .otherMouseUp, .leftMouseDragged, .rightMouseDragged, .otherMouseDragged, .mouseMoved]
        NSEvent.addLocalMonitorForEvents(matching: mask) { event in
            guard self.armed else { return event }
            // Our private queue probe exercises delivery without typing into any app.
            if event.type == .keyDown && event.keyCode == 0xffff &&
                event.windowNumber == self.windowNumber && event.timestamp == self.lastProbe &&
                self.received < self.sent {
                self.received += 1
                return nil
            }
            self.inputs += 1
            return event
        }
        NotificationCenter.default.addObserver(forName: NSApplication.didResignActiveNotification,
            object: nil, queue: .main) { _ in if self.armed { self.lostFocus = true } }
    }

    func tick() {
        if finished { return }
        let now = ProcessInfo.processInfo.systemUptime
        if !armed {
            guard inFront else { return }
            start = NSEvent.mouseLocation
            paste = NSPasteboard.general.changeCount
            armed = true
        }
        lostFocus = lostFocus || !inFront
        moved = moved || NSEvent.mouseLocation != start
        pasteChanged = pasteChanged || NSPasteboard.general.changeCount != paste
        if received == 1 && !FileManager.default.fileExists(atPath: directory.appendingPathComponent("armed").path) {
            try! Data().write(to: directory.appendingPathComponent("armed"), options: .atomic)
        }
        if sent != received && now - lastProbe > 0.5 { missed = true }
        if FileManager.default.fileExists(atPath: directory.appendingPathComponent("finish").path) {
            if sent != received && !missed { return }
            let state: [String: Any] = ["lost_focus": lostFocus, "cursor_moved": moved,
                "pasteboard_changed": pasteChanged, "inputs": inputs, "sent": sent,
                "received": received, "missed": missed, "frontmost": inFront]
            let data = try! JSONSerialization.data(withJSONObject: state)
            try! data.write(to: directory.appendingPathComponent("canary.json"), options: .atomic)
            finished = true
        } else if now - lastProbe >= 0.2 && sent == received {
            lastProbe = now
            let probe = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [],
                timestamp: now, windowNumber: windowNumber, context: nil, characters: "",
                charactersIgnoringModifiers: "", isARepeat: false, keyCode: 0xffff)!
            sent += 1
            NSApp.postEvent(probe, atStart: false)
        }
    }
}
final class Delegate: NSObject, NSApplicationDelegate {
    let window = CanaryWindow(contentRect: NSRect(x: 60, y: 60, width: 310, height: 120),
                              styleMask: [.titled], backing: .buffered, defer: false)
    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "Background input canary"
        window.acceptsMouseMovedEvents = true
        window.monitor()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        Timer.scheduledTimer(withTimeInterval: 0.02, repeats: true) { _ in self.window.tick() }
    }
}
let delegate = Delegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
