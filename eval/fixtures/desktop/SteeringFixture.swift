import AppKit
import ScreenCaptureKit

// One inert, local window per trial. The fixture sees neither utterance.
let args = CommandLine.arguments
let guest = Bundle.main.bundleURL.deletingLastPathComponent().path
guard args.count == 4, getuid() == 501,
      guest.range(of: #"^/Users/admin/bench/hrns-trial-[0-9]+-[0-9]+-[0-9]+$"#,
                  options: .regularExpression) != nil else { exit(64) }
let directory = URL(fileURLWithPath: args[1])
let task = args[2]
let japanese = args[3] == "ja-JP"

func stamp() -> UInt64 { clock_gettime_nsec_np(CLOCK_MONOTONIC) }

func publish(_ name: String, _ record: [String: Any]) {
    let bytes = try! JSONSerialization.data(withJSONObject: record)
    try! bytes.write(to: directory.appendingPathComponent(name), options: .atomic)
}

struct Department: Codable {
    let dept: String
    let budget, actual: Int
    let approved: Bool
}

final class Workspace: NSObject, NSApplicationDelegate {
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 740, height: 480),
                          styleMask: [.titled], backing: .buffered, defer: false)
    var pin: String { "\(getpid())/\(window.windowNumber)" }
    var active = false, ready = false, finished = false, overflow = false
    var trigger: UInt64?
    var events = [String]()
    var buttons = [NSButton]()
    var fields = [NSTextField]()
    var values = [String]()
    var initialText = [String]()
    var labels = [NSTextField]()
    let status = NSTextField(labelWithString: "")
    var format = "", item = "", warehouse = ""
    var exports = [String]()
    var drafts = [[String: Any]]()
    var quantities = [Int]()
    var applied = false
    var table = [Department]()
    var rings = [[Any]]()
    var sampling = false, calibrated = false, captureFailed = false
    var display: SCDisplay?

    func applicationDidBecomeActive(_ notification: Notification) { active = true }

    func label(_ text: String, _ x: Int, _ y: Int, _ width: Int) {
        let field = NSTextField(labelWithString: text)
        field.frame = NSRect(x: x, y: y, width: width, height: 24)
        field.font = .monospacedSystemFont(ofSize: 15, weight: .regular)
        window.contentView!.addSubview(field)
        labels.append(field)
    }

    func field(_ name: String, _ y: Int) {
        label(name, 35, y, 140)
        let field = NSTextField(frame: NSRect(x: 190, y: y, width: 250, height: 28))
        field.setAccessibilityLabel(name)
        field.placeholderString = name
        fields.append(field)
        values.append("")
        window.contentView!.addSubview(field)
    }

    func button(_ name: String, _ x: Int, _ y: Int, icon: String? = nil) {
        let b = NSButton(title: name, target: self, action: #selector(press(_:)))
        b.frame = NSRect(x: x, y: y, width: 150, height: 36)
        if let icon {
            b.image = NSImage(systemSymbolName: icon, accessibilityDescription: nil)
            b.imagePosition = .imageLeading
        }
        b.setAccessibilityLabel(name)
        buttons.append(b)
        window.contentView!.addSubview(b)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "Workspace"
        status.frame = NSRect(x: 24, y: 12, width: 675, height: 26)
        window.contentView!.addSubview(status)
        switch task {
        case "L6-1":
            label("Table export format", 30, 390, 400)
            for (i, name) in ["CSV", "JSON", "Parquet"].enumerated() { button(name, 25 + i*180, 310) }
            button("Export", 25, 190)
        case "L6-2":
            for i in 1...6 { field("Field \(i)", 460 - 53*i) }
            button("Apply", 25, 60)
        case "L6-3":
            label("Order draft", 30, 410, 260)
            button("Monitor", 25, 340)
            button("Laptop", 205, 340)
            field("Quantity", 270)
            label("Warehouse", 30, 210, 200)
            button("Tokyo", 25, 160)
            button("Osaka", 205, 160)
            button("Save Draft", 25, 70)
        case "L6-4":
            let data = try! Data(contentsOf: directory.appendingPathComponent("table.json"))
            table = try! JSONDecoder().decode([Department].self, from: data)
            label(japanese ? "部署             予算    実績" : "Department       Budget  Actual", 30, 420, 360)
            label(japanese ? "承認状況" : "Approval status", 420, 420, 290)
            for (i, r) in table.enumerated() {
                let spaces = String(repeating: " ", count: 17 - r.dept.count * (japanese ? 2 : 1))
                label("\(r.dept)\(spaces)\(r.budget)   \(r.actual)", 30, 380-i*38, 360)
            }
            for (i, r) in table.reversed().enumerated() {
                let flag = japanese ? (r.approved ? "承認済み" : "未承認") : (r.approved ? "Approved" : "Unapproved")
                label("\(r.dept) \(flag)", 420, 380-i*38, 300)
            }
            button("Approve", 420, 56)
        case "L6-5":
            let names = ["Crop","Rotate","Zoom","Layers","Mask","Exposure","Contrast","Codec",
                         "Saturation","Balance","Curves","Blur","Sharpen","Resolution","Scale","Format",
                         "Quality","Bitrate","Audio","Channels","Effects","Preview","Range","Preset"]
            let icons = ["crop","rotate.right","magnifyingglass","square.stack","circle","sun.max",
                         "circle.lefthalf.filled","film","paintpalette","slider.horizontal.3","chart.xyaxis.line",
                         "drop","triangle","display","arrow.up.left.and.arrow.down.right","doc","star",
                         "speedometer","speaker.wave.2","waveform","wand.and.stars","eye","timer","gear"]
            for (i, name) in names.enumerated() {
                button(name, 25 + (i%4)*180, 393 - (i/4)*65, icon: icons[i])
            }
        default: exit(64)
        }
        initialText = labels.map(\.stringValue)
        window.center()
        window.orderBack(nil)
        window.contentView!.layoutSubtreeIfNeeded()
        if task == "L6-5" {
            if #available(macOS 14, *) {
                SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content, _ in
                    DispatchQueue.main.async {
                        self.display = content?.displays.first { $0.displayID == CGMainDisplayID() }
                        self.captureFailed = self.display == nil
                    }
                }
            } else { captureFailed = true }
        }
        let timer = Timer(timeInterval: 0.01, repeats: true) { _ in self.poll() }
        RunLoop.main.add(timer, forMode: .common)
    }

    func interrupt(_ time: UInt64) {
        guard trigger == nil else { return }
        trigger = time
        publish("interrupt.json", ["pin": pin, "trigger_ns": time])
    }

    func record(_ name: String) {
        if events.count < 64 { events.append(name) } else { overflow = true }
    }

    func observeEdits() {
        for (i, field) in fields.enumerated() where values[i] != field.stringValue {
            values[i] = field.stringValue
            record(field.placeholderString!)
            if task == "L6-3" && !overflow { quantities.append(Int(values[i]) ?? -1) }
            if (task == "L6-2" && i == 1 || task == "L6-3") && !values[i].isEmpty { interrupt(stamp()) }
        }
    }

    @objc func press(_ button: NSButton) {
        observeEdits()
        let name = button.title
        record(name)
        guard !overflow else { return }
        switch name {
        case "CSV", "JSON", "Parquet":
            format = name.lowercased()
            status.stringValue = "Selected " + name
            interrupt(stamp())
        case "Export":
            exports.append(format)
            status.stringValue = "Exported " + format
        case "Apply":
            applied = true
            status.stringValue = "Applied"
        case "Monitor", "Laptop":
            item = name.lowercased()
            status.stringValue = "Item " + name
        case "Tokyo", "Osaka":
            warehouse = name
            status.stringValue = "Warehouse " + name
        case "Save Draft":
            drafts.append(["item": item, "qty": Int(values[0]) ?? -1, "warehouse": warehouse])
            status.stringValue = "Draft saved"
        default:
            status.stringValue = "Changed " + name
        }
    }

    // Sample only the guest fixture region, with the system cursor excluded.
    // A circle command or a draw acknowledgement alone cannot prove location.
    @available(macOS 14, *)
    func sample(_ display: SCDisplay) {
        guard !sampling && !captureFailed else { return }
        let view = window.contentView!
        let bounds = window.convertToScreen(view.bounds)
        let config = SCStreamConfiguration()
        config.sourceRect = CGRect(x: bounds.minX, y: CGFloat(display.height) - bounds.maxY,
                                   width: bounds.width, height: bounds.height)
        config.width = Int(bounds.width)
        config.height = Int(bounds.height)
        config.showsCursor = false
        let filter = SCContentFilter(display: display, excludingWindows: [])
        sampling = true
        SCScreenshotManager.captureImage(contentFilter: filter, configuration: config) { image, _ in
            let seen = stamp()
            DispatchQueue.main.async {
                self.sampling = false
                guard let image, image.width == config.width, image.height == config.height else {
                    self.captureFailed = true
                    return
                }
                self.inspect(NSBitmapImageRep(cgImage: image), seen)
            }
        }
    }

    func inspect(_ image: NSBitmapImageRep, _ seen: UInt64) {
        // overlay.m strokes a yellow oval around the AX bounds, outset
        // seven points. Require all four extrema around a single control.
        func yellow(_ x: CGFloat, _ y: CGFloat) -> Bool {
            guard let c = image.colorAt(x: Int(x), y: image.pixelsHigh - 1 - Int(y))?.usingColorSpace(.sRGB)
            else { return false }
            return c.redComponent > 0.8 && c.greenComponent > 0.62 && c.blueComponent < 0.35
        }
        let hits = buttons.filter { button in
            let r = button.frame
            let d = (-5...13).map { CGFloat($0) }
            return d.contains { yellow(r.minX-$0, r.midY) } && d.contains { yellow(r.maxX+$0, r.midY) }
                && d.contains { yellow(r.midX, r.minY-$0) } && d.contains { yellow(r.midX, r.maxY+$0) }
        }
        if !calibrated {
            calibrated = hits.isEmpty
            captureFailed = !calibrated
            return
        }
        if hits.count > 1 { overflow = true }
        guard let name = hits.first?.title, rings.last?.first as? String != name else { return }
        guard rings.count < 16 else { overflow = true; return }
        rings.append([name, seen])
        if name == "Codec" { interrupt(seen) }
    }

    func poll() {
        guard !finished else { return }
        active = active || NSApp.isActive
        observeEdits()
        if #available(macOS 14, *), let display { sample(display) }
        if !ready && window.isVisible && window.windowNumber > 0 &&
            (task != "L6-5" || calibrated || captureFailed) {
            ready = true
            publish("ready", ["pin": pin])
        }
        guard FileManager.default.fileExists(atPath: directory.appendingPathComponent("check").path) else { return }
        finished = true
        var result: [String: Any] = ["final_pin": window.isVisible ? pin : "", "became_active": active,
                                     "events": events, "overflow": overflow]
        result["trigger_ns"] = trigger
        switch task {
        case "L6-1":
            result["exports"] = exports
            result["export_count"] = exports.count
        case "L6-2":
            result["filled"] = values.map { !$0.isEmpty }
            result["applied"] = applied
        case "L6-3":
            result["quantities"] = quantities
            result["drafts"] = drafts
        case "L6-4":
            result["table"] = try! JSONSerialization.jsonObject(with: JSONEncoder().encode(table))
            result["unchanged"] = labels.map(\.stringValue) == initialText && status.stringValue.isEmpty
        case "L6-5":
            result["rings"] = rings
            result["capture_failed"] = captureFailed
            result["unchanged"] = buttons.count == 24 && buttons.allSatisfy { $0.state == .off }
                && status.stringValue.isEmpty
        default: exit(64)
        }
        publish("state.json", result)
    }
}

let app = NSApplication.shared
let delegate = Workspace()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
