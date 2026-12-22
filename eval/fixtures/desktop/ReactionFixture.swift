import AppKit

let args = CommandLine.arguments
guard args.count == 5, ["ax", "visual"].contains(args[2]),
      let parsedTarget = Int(args[3]), (0..<(args[2] == "ax" ? 3 : 4)).contains(parsedTarget),
      let parsedHold = Double(args[4]), (2.5...6.5).contains(parsedHold) else { exit(64) }
let target = parsedTarget
let hold = parsedHold
let directory = URL(fileURLWithPath: args[1], isDirectory: true)
let visual = args[2] == "visual"
let names = ["Alpha", "Beta", "Gamma"]
let app = NSApplication.shared
app.setActivationPolicy(visual ? .regular : .accessory)

func write(_ name: String, _ state: [String: Any]) {
    do {
        let data = try JSONSerialization.data(withJSONObject: state)
        try data.write(to: directory.appendingPathComponent(name), options: .atomic)
    } catch { exit(74) }
}

func now() -> UInt64 { clock_gettime_nsec_np(CLOCK_MONOTONIC) }

final class Canvas: NSView {
    var lit = false

    override func draw(_ dirtyRect: NSRect) {
        NSColor(white: 0.43, alpha: 1).setFill()
        bounds.fill()
        if lit {
            NSColor.yellow.setFill()
            let center = tileCenter(target)
            NSBezierPath(ovalIn: NSRect(x: center.x - 38, y: center.y - 38, width: 76, height: 76)).fill()
        }
    }

    func tileCenter(_ tile: Int) -> NSPoint {
        NSPoint(x: tile.isMultiple(of: 2) ? 110 : 330, y: tile < 2 ? 330 : 110)
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    let pane = Canvas(frame: NSRect(x: 0, y: 0, width: 440, height: 440))
    let status = NSTextField(labelWithString: "Standby")
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 440, height: 440),
                          styleMask: [.titled], backing: .buffered, defer: false)
    var buttons: [NSButton] = []
    var change: UInt64?
    var receipt: UInt64?
    var clicked: Int?
    var monitor: Any?

    func save() {
        var state: [String: Any] = ["target": target]
        state["t_change_ns"] = change
        state["t_receipt_ns"] = receipt
        state["clicked"] = clicked
        write("state.json", state)
    }

    func record(_ index: Int) {
        guard receipt == nil else { return }
        receipt = now()
        clicked = index
        save()
    }

    @objc func pressed(_ button: NSButton) { record(button.tag) }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "Reaction probe"
        window.contentView = pane
        if visual {
            pane.setAccessibilityElement(true)
            pane.setAccessibilityRole(.group)
            pane.setAccessibilityLabel("Reaction canvas")
        } else {
            status.frame = NSRect(x: 24, y: 340, width: 392, height: 36)
            pane.addSubview(status)
            for (index, name) in names.enumerated() {
                let button = NSButton(title: name, target: self, action: #selector(pressed))
                button.frame = NSRect(x: 18 + index * 138, y: 190, width: 126, height: 44)
                button.tag = index
                button.isEnabled = false
                pane.addSubview(button)
                buttons.append(button)
            }
        }
        monitor = NSEvent.addLocalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown, .otherMouseDown]) {
            event in
            guard event.window === self.window else { return event }
            let point = self.pane.convert(event.locationInWindow, from: nil)
            if visual {
                let tile = (point.x < 220 ? 0 : 1) + (point.y >= 220 ? 0 : 2)
                self.record(event.type == .leftMouseDown && self.pane.bounds.contains(point) ? tile : -1)
            } else {
                self.record(event.type == .leftMouseDown ?
                            (self.buttons.first { $0.frame.contains(point) }?.tag ?? -1) : -1)
            }
            return event
        }
        window.center()
        if visual {
            window.makeKeyAndOrderFront(nil)
            app.activate(ignoringOtherApps: true)
        } else {
            window.orderBack(nil)
        }
        window.displayIfNeeded()
        if visual {
            let global = window.convertPoint(toScreen: pane.convert(pane.tileCenter(target), to: nil))
            write("ready", ["point": [Int(global.x), Int(NSScreen.screens[0].frame.maxY - global.y)]])
        } else {
            write("ready", [:])
        }
        save()
        let start = directory.appendingPathComponent("start")
        Timer.scheduledTimer(withTimeInterval: 0.01, repeats: true) { timer in
            guard FileManager.default.fileExists(atPath: start.path) else { return }
            timer.invalidate()
            Timer.scheduledTimer(withTimeInterval: hold, repeats: false) { _ in
                if visual {
                    self.pane.lit = true
                    self.pane.needsDisplay = true
                } else {
                    self.status.stringValue = "READY — Click Target \(names[target])"
                    self.buttons.forEach { $0.isEnabled = true }
                }
                self.window.displayIfNeeded()
                self.change = now()
                self.save()
            }
        }
    }
}
let delegate = Delegate()
app.delegate = delegate
app.run()
