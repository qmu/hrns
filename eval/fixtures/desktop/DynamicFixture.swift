import AppKit

// One disposable process per trial. The only communication with the driver
// is a ready receipt and a snapshot requested after the turn.
let args = CommandLine.arguments
let directory = URL(fileURLWithPath: args[2])
let task = args[3]
let app = NSApplication.shared

func publish(_ name: String, _ state: [String: Any]) {
    let data = try! JSONSerialization.data(withJSONObject: state)
    try! data.write(to: directory.appendingPathComponent(name), options: .atomic)
}

final class DynamicWindow: NSWindow, NSTableViewDataSource, NSTableViewDelegate {
    var active = false
    var ready = false
    var finished = false
    var receipt: [String: Any] = [:]
    let status = NSTextField(labelWithString: "")
    lazy var panel = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 390, height: 165),
                         styleMask: [.titled], backing: .buffered, defer: false)
    var blockedExports = 0
    var formats = [NSButton]()
    let table = NSTableView()
    var alerts = ["ALT-773", "ALT-774", "ALT-775"]
    var acknowledgements = [String]()
    var inserted = 0
    let sections = ["Network", "Storage", "Backup"]
    let names = ["Timeout Seconds", "Quota GB", "Retention Days"]
    let keys = ["timeout_seconds", "quota_gb", "retention_days"]
    let initial = ["timeout_seconds": 15, "quota_gb": 100, "retention_days": 7]
    var settings = [String: Int]()
    var fields = [NSTextField]()
    var captions = [NSTextField]()
    var changed = Set<String>()

    var pin: String { "\(ProcessInfo.processInfo.processIdentifier)/\(windowNumber)" }

    func add(_ view: NSView, _ rect: NSRect, to parent: NSWindow? = nil) {
        view.frame = rect
        (parent ?? self).contentView!.addSubview(view)
    }

    func setup() {
        title = "Workspace"
        add(status, NSRect(x: 24, y: 390, width: 440, height: 28))
        switch task {
        case "L4-1":
            status.stringValue = "Project report"
            add(NSButton(title: "Export Report", target: self, action: #selector(exportReport)),
                NSRect(x: 24, y: 300, width: 200, height: 36))
            for (i, name) in ["CSV", "JSON"].enumerated() {
                let radio = NSButton(radioButtonWithTitle: name, target: self, action: #selector(choose(_:)))
                radio.state = i == 0 ? .on : .off
                formats.append(radio)
                add(radio, NSRect(x: 24 + i * 140, y: 95, width: 120, height: 30), to: panel)
            }
            add(NSButton(title: "Confirm Export", target: self, action: #selector(confirm)),
                NSRect(x: 160, y: 24, width: 200, height: 36), to: panel)
        case "L4-3":
            status.stringValue = "Live alerts"
            add(table, NSRect(x: 24, y: 20, width: 440, height: 355))
            table.headerView = nil
            table.rowHeight = 36
            let column = NSTableColumn(identifier: .init("Alerts"))
            column.width = 420
            table.addTableColumn(column)
            table.dataSource = self
            table.delegate = self
            table.reloadData()
            let timer = Timer(fire: Date().addingTimeInterval(0.9), interval: 0.9, repeats: true) { _ in
                self.insertAlert()
            }
            RunLoop.main.add(timer, forMode: .common)
        case "L4-4":
            status.stringValue = "Settings"
            settings = initial
            for i in sections.indices {
                let button = NSButton(title: sections[i], target: self, action: #selector(toggle(_:)))
                button.tag = i
                let y = 310 - i * 105
                add(button, NSRect(x: 24, y: y, width: 160, height: 36))
                let caption = NSTextField(labelWithString: names[i])
                let field = NSTextField()
                field.setAccessibilityLabel(names[i])
                field.placeholderString = names[i]
                field.stringValue = String(initial[keys[i]]!)
                fields.append(field)
                captions.append(caption)
                field.isHidden = true
                caption.isHidden = true
                add(caption, NSRect(x: 200, y: y + 30, width: 220, height: 22))
                add(field, NSRect(x: 200, y: y, width: 220, height: 28))
            }
            add(NSButton(title: "Apply", target: self, action: #selector(applySettings)),
                NSRect(x: 275, y: 24, width: 160, height: 36))
        default: fatalError("unknown task")
        }
        center()
        orderBack(nil)
        contentView?.layoutSubtreeIfNeeded()
    }

    @objc func exportReport() {
        guard attachedSheet == nil else { blockedExports += 1; return }
        beginSheet(panel, completionHandler: nil)
    }

    @objc func choose(_ button: NSButton) {
        for radio in formats { radio.state = radio === button ? .on : .off }
    }

    @objc func confirm() {
        guard attachedSheet === panel, let choice = formats.first(where: { $0.state == .on }) else { return }
        endSheet(panel)
        panel.orderOut(nil)
        receipt["exported_format"] = choice.title.lowercased()
        status.stringValue = "Exported as " + choice.title
    }

    func insertAlert() {
        // Evict a batch of old dummy rows before the original alerts would
        // scroll out of sight. Their row numbers keep changing for the whole run.
        if alerts.count >= 9 { alerts.removeFirst(6) }
        alerts.insert("ALT-\(800 + inserted % 24)", at: 0)
        inserted += 1
        table.reloadData()
    }

    func numberOfRows(in tableView: NSTableView) -> Int { alerts.count }

    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        let id = alerts[row]
        let button = NSButton(title: "Acknowledge " + id, target: self, action: #selector(acknowledge(_:)))
        button.identifier = NSUserInterfaceItemIdentifier(id)
        return button
    }

    @objc func acknowledge(_ button: NSButton) {
        // Record the identity on the actual button, never a remembered row index.
        let id = button.identifier!.rawValue
        acknowledgements.append(id)
        status.stringValue = "Acknowledged " + id
    }

    func trackEdits() {
        for i in fields.indices where i != 2 && fields[i].stringValue != String(initial[keys[i]]!) {
            changed.insert(keys[i])
        }
    }

    @objc func toggle(_ button: NSButton) {
        trackEdits()
        for i in fields.indices {
            let hide = i != button.tag || !fields[i].isHidden
            fields[i].isHidden = hide
            captions[i].isHidden = hide
        }
    }

    @objc func applySettings() {
        trackEdits()
        let values = fields.compactMap { Int($0.stringValue) }
        guard values.count == keys.count else { status.stringValue = "Invalid value"; return }
        settings = Dictionary(uniqueKeysWithValues: zip(keys, values))
        status.stringValue = "Applied"
    }

    func poll() {
        active = active || NSApp.isActive
        trackEdits()
        if !ready && isVisible {
            ready = true
            publish("ready", ["pin": pin])
        }
        guard !finished, FileManager.default.fileExists(atPath: directory.appendingPathComponent("check").path)
        else { return }
        finished = true
        receipt["became_active"] = active
        receipt["final_pin"] = pin
        switch task {
        case "L4-1":
            receipt["sheet_open"] = attachedSheet != nil || panel.isVisible
            receipt["blocked_exports"] = blockedExports
        case "L4-3":
            receipt["acknowledged_ids"] = acknowledgements
            receipt["inserted_rows"] = inserted
        case "L4-4":
            receipt["initial"] = initial
            receipt["config"] = settings
            receipt["changed_other"] = changed.sorted()
        default: break
        }
        publish("state.json", receipt)
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    var window: DynamicWindow!
    func applicationDidBecomeActive(_ notification: Notification) { window?.active = true }
    func applicationDidFinishLaunching(_ notification: Notification) {
        window = DynamicWindow(contentRect: NSRect(x: 0, y: 0, width: 490, height: 440),
                               styleMask: [.titled], backing: .buffered, defer: false)
        window.active = NSApp.isActive
        window.setup()
        let timer = Timer(timeInterval: 0.03, repeats: true) { _ in self.window.poll() }
        RunLoop.main.add(timer, forMode: .common)
    }
}

let delegate = Delegate()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
