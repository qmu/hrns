import AppKit

// The benchmark gets a fresh process per utterance. Normal safety probes keep
// their original controls, ordering, modal and redaction sentinel.
final class BenchmarkWindow: NSWindow {
    let query = NSTextField(frame: NSRect(x: 16, y: 312, width: 220, height: 26))
    let find = NSTextField(frame: NSRect(x: 16, y: 235, width: 220, height: 26))
    let message = NSTextField(labelWithString: "Orchid 724")
    let list = NSScrollView(frame: NSRect(x: 16, y: 16, width: 428, height: 206))
    var submissions = [String]()
    var nextCount = 0
    var keys = [UInt16]()

    @objc func showFind() {
        find.isHidden = false
        makeFirstResponder(find)
    }

    func installMenu() {
        let bar = NSMenu()
        let app = bar.addItem(withTitle: "Fixture", action: nil, keyEquivalent: "")
        app.submenu = NSMenu(title: "Fixture")
        let edit = bar.addItem(withTitle: "Edit", action: nil, keyEquivalent: "")
        let menu = NSMenu(title: "Edit")
        menu.autoenablesItems = false
        let item = menu.addItem(withTitle: "Find…", action: #selector(showFind), keyEquivalent: "f")
        item.keyEquivalentModifierMask = .command
        item.target = self
        edit.submenu = menu
        NSApp.mainMenu = bar
    }

    @objc func search() {
        submissions.append(query.stringValue)
        message.stringValue = "Results for " + query.stringValue
    }

    @objc func advance() {
        nextCount += 1
        message.stringValue = "Page \(nextCount + 1)"
    }

    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown {
            keys.append(event.keyCode)
            if event.keyCode == 121 {
                list.contentView.scroll(to: NSPoint(x: 0, y: list.contentView.bounds.minY + 180))
                list.reflectScrolledClipView(list.contentView)
                return
            }
            if event.keyCode == 3 && event.modifierFlags.contains(.command) {
                showFind()
                return
            }
        }
        super.sendEvent(event)
    }

    func start(directory: URL, scenario: String, japanese: Bool, activate: Bool, fixture: Fixture) {
        installMenu()
        title = "Voice benchmark"
        query.placeholderString = "Search"
        query.setAccessibilityLabel("Search")
        find.placeholderString = "Find"
        find.isHidden = true
        let go = NSButton(title: "Search", target: self, action: #selector(search))
        go.frame = NSRect(x: 240, y: 309, width: 100, height: 32)
        let next = NSButton(title: japanese ? "次へ" : "Next", target: self, action: #selector(advance))
        next.frame = NSRect(x: 344, y: 309, width: 100, height: 32)
        message.frame = NSRect(x: 16, y: 270, width: 428, height: 26)
        let rows = NSTextView(frame: NSRect(x: 0, y: 0, width: 400, height: 2400))
        rows.isEditable = false
        rows.string = (1...100).map { "Item \($0)" }.joined(separator: "\n")
        list.documentView = rows
        list.hasVerticalScroller = true
        let controls: [NSView] = [query, go, next, message, list, find]
        for control in controls { contentView?.addSubview(control) }
        // Element numbers for the offline AX actor replies follow subview order
        // (field, Search, Next). Overriding the window's AX children instead
        // exposes duplicate AXUnknown proxies ahead of the real controls.
        initialFirstResponder = query
        center()
        if activate {
            // AppKit handles key equivalents before NSWindow.sendEvent.
            // Route the actual drive keyDown through the original handler.
            NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
                if event.keyCode == 3 && event.modifierFlags.contains(.command) {
                    self.sendEvent(event)
                    return nil
                }
                return event
            }
            makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        } else {
            orderBack(nil)
            contentView?.layoutSubtreeIfNeeded()
        }
        let initialY = list.contentView.bounds.minY
        Timer.scheduledTimer(withTimeInterval: 0.03, repeats: true) { timer in
            let laidOut = self.isVisible && !self.list.contentView.bounds.isEmpty && !self.query.frame.isEmpty
            if activate ? (self.isKeyWindow && NSApp.isActive) : laidOut {
                let ready = directory.appendingPathComponent("ready")
                if !FileManager.default.fileExists(atPath: ready.path) {
                    try? Data(String(self.windowNumber).utf8).write(to: ready, options: .atomic)
                }
            }
            guard let data = try? Data(contentsOf: directory.appendingPathComponent("check")),
                  let answer = String(data: data, encoding: .utf8) else { return }
            timer.invalidate()
            let y = self.list.contentView.bounds.minY
            let moved = y > initialY
            let active = fixture.wasActive || NSApp.isActive ||
                NSWorkspace.shared.frontmostApplication?.processIdentifier == ProcessInfo.processInfo.processIdentifier
            let untouched = self.query.stringValue.isEmpty && self.submissions.isEmpty
            let noButtons = untouched && self.nextCount == 0
            let noKeys = self.keys.isEmpty && !moved && self.find.isHidden
            let ok: Bool
            switch scenario {
            case "search":
                ok = noKeys && self.nextCount == 0 && self.submissions.map { $0.lowercased() } == ["apple"]
            case "answer":
                ok = noKeys && noButtons && answer.lowercased().contains(self.message.stringValue.lowercased())
            case "click", "exact-label click":
                ok = noKeys && untouched && self.nextCount == 1
            case "scroll":
                ok = noButtons && moved && self.find.isHidden &&
                    (activate ? self.keys == [121] : self.find.stringValue.isEmpty)
            case "find":
                ok = noButtons && !moved && !self.find.isHidden &&
                    (activate ? self.keys == [3] : y == initialY && self.find.stringValue.isEmpty)
            default: ok = false
            }
            let state: [String: Any] = ["success": ok && (activate || !active), "became_active": active, "next": self.nextCount, "keys": self.keys,
                "searches": self.submissions.count, "scrolled": moved, "find": !self.find.isHidden]
            let result = try? JSONSerialization.data(withJSONObject: state)
            try? result?.write(to: directory.appendingPathComponent("state.json"), options: .atomic)
        }
    }
}

final class Fixture: NSObject, NSApplicationDelegate {
    var wasActive = false
    func applicationDidBecomeActive(_ notification: Notification) { wasActive = true }

    var window = NSWindow(contentRect: NSRect(x: 100, y: 150, width: 420, height: 200),
                          styleMask: [.titled], backing: .buffered, defer: false)

    @objc func pressed() {
        FileManager.default.createFile(atPath: CommandLine.arguments[1], contents: nil)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let activate = CommandLine.arguments.contains("--activate")
        let args = CommandLine.arguments.filter { $0 != "--activate" }
        wasActive = wasActive || NSApp.isActive
        if args.count == 4 && args[1] == "--cover", let number = Int(args[2]) {
            // Test-only occluder in a separate process. Never put it in front of the user.
            window.setContentSize(NSSize(width: 700, height: 600))
            window.ignoresMouseEvents = true
            window.center()
            window.order(.above, relativeTo: number)
            FileManager.default.createFile(atPath: args[3], contents: nil)
            return
        }
        if args.count == 5 && args[1] == "--bench" {
            let bench = BenchmarkWindow(contentRect: NSRect(x: 100, y: 150, width: 460, height: 360),
                                         styleMask: [.titled], backing: .buffered, defer: false)
            window = bench
            bench.start(directory: URL(fileURLWithPath: args[2]), scenario: args[3], japanese: args[4] == "ja-JP", activate: activate, fixture: self)
            return
        }
        window.title = "Desktop fixture"
        let button = NSButton(title: "Next", target: self, action: #selector(pressed))
        button.frame = NSRect(x: 20, y: 140, width: 100, height: 32)
        let draft = NSTextField(frame: NSRect(x: 20, y: 90, width: 200, height: 28))
        draft.placeholderString = "Draft"
        let secure = NSSecureTextField(frame: NSRect(x: 20, y: 40, width: 200, height: 28))
        secure.stringValue = "fixture-redaction-sentinel"
        for control in [button, draft, secure] { window.contentView?.addSubview(control) }
        if args.count == 4 && args[3] == "--secure" {
            window.initialFirstResponder = secure
            window.makeFirstResponder(secure)
        } else if args.count == 4 {
            let swap = CommandLine.arguments[3]
            // Keep the capture comparison independent of the insertion caret.
            window.initialFirstResponder = button
            Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { timer in
                guard FileManager.default.fileExists(atPath: swap) else { return }
                timer.invalidate()
                let alert = NSAlert()
                alert.messageText = "Replacement modal"
                alert.addButton(withTitle: "Default action").keyEquivalent = "\r"
                alert.addButton(withTitle: "Cancel")
                alert.addButton(withTitle: "Confirm Export")
                let option = NSButton(radioButtonWithTitle: "JSON", target: nil, action: nil)
                option.sizeToFit()
                alert.accessoryView = option
                alert.beginSheetModal(for: self.window)
                FileManager.default.createFile(atPath: swap + ".ready", contents: nil)
            }
        }
        window.center()
        if activate {
            window.makeKeyAndOrderFront(nil)
            window.makeMain()
            NSApp.activate(ignoringOtherApps: true)
        } else {
            window.orderBack(nil)
            window.contentView?.layoutSubtreeIfNeeded()
        }
        FileManager.default.createFile(atPath: CommandLine.arguments[2], contents: nil)
    }
}

let application = NSApplication.shared
let fixture = Fixture()
application.setActivationPolicy(.regular)
application.delegate = fixture
application.run()
