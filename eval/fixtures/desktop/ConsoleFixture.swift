import AppKit
import CryptoKit

// One process and one window per trial. No expected values enter the app.
let directory = URL(fileURLWithPath: CommandLine.arguments[1])
func publish(_ file: String, _ record: [String: Any]) {
    let bytes = try! JSONSerialization.data(withJSONObject: record)
    try! bytes.write(to: directory.appendingPathComponent(file), options: .atomic)
}

final class Console: NSObject, NSApplicationDelegate, NSTabViewDelegate {
    lazy var window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 480, height: 330),
                               styleMask: [.titled], backing: .buffered, defer: false)
    let tabs = NSTabView(frame: NSRect(x: 20, y: 76, width: 440, height: 230))
    let status = NSTextField(labelWithString: "Pending changes")
    var fields = [String: NSTextField]()
    var edits = [String: [[UInt8]]]()
    var applied = [String: [UInt8]]()
    var beforeSwitch = [String: [UInt8]]()
    var lost = false
    var active = false
    var ready = false
    var finished = false
    var pin: String { "\(ProcessInfo.processInfo.processIdentifier)/\(window.windowNumber)" }

    func applicationDidBecomeActive(_ notification: Notification) { active = true }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "Service Console"
        window.contentView!.addSubview(tabs)
        for (name, labels) in [("Connection", ["Port", "Timeout"]), ("Retry", ["Retries"])] {
            let item = NSTabViewItem(identifier: name)
            item.label = name
            let pane = NSView(frame: tabs.contentRect)
            for (i, label) in labels.enumerated() {
                let y = 120 - 54 * i
                let caption = NSTextField(labelWithString: label)
                caption.frame = NSRect(x: 28, y: y, width: 120, height: 24)
                let field = NSTextField(frame: NSRect(x: 170, y: y, width: 190, height: 28))
                field.placeholderString = label
                field.setAccessibilityLabel(label)
                fields[label.lowercased()] = field
                pane.addSubview(caption)
                pane.addSubview(field)
            }
            item.view = pane
            tabs.addTabViewItem(item)
        }
        tabs.selectTabViewItem(at: 0)
        tabs.delegate = self
        let apply = NSButton(title: "Apply", target: self, action: #selector(applyChanges))
        apply.frame = NSRect(x: 312, y: 22, width: 144, height: 36)
        status.frame = NSRect(x: 26, y: 26, width: 260, height: 24)
        window.contentView!.addSubview(status)
        window.contentView!.addSubview(apply)
        window.center()
        window.orderBack(nil)
        window.contentView!.layoutSubtreeIfNeeded()
        let timer = Timer(timeInterval: 0.03, repeats: true) { _ in self.poll() }
        RunLoop.main.add(timer, forMode: .common)
    }

    func snapshot() -> [String: [UInt8]] {
        let values = fields.mapValues { Array(SHA256.hash(data: Data($0.stringValue.utf8))) }
        for (name, value) in values where fields[name]?.stringValue.isEmpty == false {
            if edits[name]?.last != value {
                if (edits[name]?.count ?? 0) >= 64 { lost = true }
                else { edits[name, default: []].append(value) }
            }
        }
        return values
    }

    func tabView(_ tabView: NSTabView, willSelect tabViewItem: NSTabViewItem?) {
        beforeSwitch = snapshot()
    }

    func tabView(_ tabView: NSTabView, didSelect tabViewItem: NSTabViewItem?) {
        if snapshot() != beforeSwitch { lost = true }
    }

    @objc func applyChanges() {
        applied = snapshot()
        status.stringValue = "Applied"
    }

    func poll() {
        active = active || NSApp.isActive
        let current = snapshot()
        // An inactive app can have a visible sole window but no main window.
        // The parent still checks the AX candidate against this exact CG ID.
        if !ready && window.isVisible && window.windowNumber > 0 {
            ready = true
            publish("ready", ["pin": pin])
        }
        guard !finished, FileManager.default.fileExists(atPath: directory.appendingPathComponent("check").path)
        else { return }
        finished = true
        publish("state.json", ["final_pin": window.isVisible ? pin : "",
                               "became_active": active, "lost_edits": lost, "edits": edits,
                               "applied_config": applied == current ? applied : [:]])
    }
}

let app = NSApplication.shared
let delegate = Console()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
