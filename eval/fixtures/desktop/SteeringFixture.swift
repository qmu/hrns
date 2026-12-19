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
    var calibrated = false, captureFailed = false
    var stream: SCStream?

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
        case "capture-check":
            // No window, controls or task. Exercise display capture before
            // the existing guest alert check, outside Canary's measurements.
            startObserver()
            return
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
        // A guide needs a visible target. Keep Canary key and immediately
        // above the fixture, without hiding the controls behind Finder.
        if task == "L6-5",
           let front = NSWorkspace.shared.frontmostApplication,
           front.bundleIdentifier?.hasPrefix("org.example.desktopfixture.canary.") == true,
           let list = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]],
           let canary = list.first(where: {
               ($0[kCGWindowOwnerPID as String] as? pid_t) == front.processIdentifier &&
               ($0[kCGWindowLayer as String] as? Int) == 0
           }), let number = canary[kCGWindowNumber as String] as? Int {
            window.order(.below, relativeTo: number)
        } else {
            window.orderBack(nil)
            if task == "L6-5" { captureFailed = true }
        }
        window.contentView!.layoutSubtreeIfNeeded()
        if task == "L6-5" && !captureFailed {
            startObserver()
        }
        let timer = Timer(timeInterval: 0.01, repeats: true) { _ in self.poll() }
        RunLoop.main.add(timer, forMode: .common)
    }

    func startObserver() {
        guard #available(macOS 14, *) else { captureFailed = true; return }
        SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content, _ in
            DispatchQueue.main.async {
                guard let display = content?.displays.first(where: { $0.displayID == CGMainDisplayID() })
                else { self.captureFailed = true; return }
                self.sample(display)
            }
        }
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
        // One bounded capture session per guide, not a new screen recording
        // request every timer tick. No audio, pointer or retained frames.
        let view = window.contentView!
        let bounds = task == "capture-check" ? CGRect(x: 0, y: 0, width: 16, height: 16)
                                              : window.convertToScreen(view.bounds)
        let config = SCStreamConfiguration()
        config.sourceRect = CGRect(x: bounds.minX, y: display.frame.height - bounds.maxY,
                                   width: bounds.width, height: bounds.height)
        config.width = Int(bounds.width)
        config.height = Int(bounds.height)
        config.showsCursor = false
        let filter = SCContentFilter(display: display, excludingWindows: [])
        config.colorSpaceName = CGColorSpace.sRGB
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.minimumFrameInterval = CMTime(value: 1, timescale: 30)
        config.queueDepth = 3
        config.capturesAudio = false
        let capture = SCStream(filter: filter, configuration: config, delegate: self)
        do {
            try capture.addStreamOutput(self, type: .screen, sampleHandlerQueue: .main)
            stream = capture
            capture.startCapture(completionHandler: { error in
                if error != nil { DispatchQueue.main.async { self.captureFailed = true } }
            })
        } catch { captureFailed = true }
    }

    func inspect(_ image: CVPixelBuffer, _ seen: UInt64) {
        // CV rows start at the top. Keep the same four-extrema test in
        // sRGB and sample only while the current frame is locked.
        guard CVPixelBufferGetWidth(image) == Int(window.contentView!.bounds.width),
              CVPixelBufferGetHeight(image) == Int(window.contentView!.bounds.height),
              CVPixelBufferGetPixelFormatType(image) == kCVPixelFormatType_32BGRA,
              CVPixelBufferLockBaseAddress(image, .readOnly) == kCVReturnSuccess
        else { captureFailed = true; return }
        defer { CVPixelBufferUnlockBaseAddress(image, .readOnly) }
        guard let bytes = CVPixelBufferGetBaseAddress(image)?.assumingMemoryBound(to: UInt8.self)
        else { captureFailed = true; return }
        func yellow(_ x: CGFloat, _ y: CGFloat) -> Bool {
            let row = CVPixelBufferGetHeight(image) - 1 - Int(y)
            guard (0..<CVPixelBufferGetHeight(image)).contains(row),
                  (0..<CVPixelBufferGetWidth(image)).contains(Int(x)) else { return false }
            let i = row * CVPixelBufferGetBytesPerRow(image) + Int(x) * 4
            return CGFloat(bytes[i+2])/255 > 0.8 && CGFloat(bytes[i+1])/255 > 0.62 && CGFloat(bytes[i])/255 < 0.35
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
        if !ready && window.isVisible && window.windowNumber > 0 &&
            (task != "L6-5" || calibrated || captureFailed) {
            ready = true
            publish("ready", ["pin": pin])
        }
        guard FileManager.default.fileExists(atPath: directory.appendingPathComponent("check").path) else { return }
        finished = true
        stream?.stopCapture(completionHandler: nil)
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

extension Workspace: SCStreamOutput, SCStreamDelegate {
    func stream(_ stream: SCStream, didStopWithError error: Error) {
        DispatchQueue.main.async { self.captureFailed = true }
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard !finished, !captureFailed, type == .screen, sample.isValid,
              let frames = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                  as? [[SCStreamFrameInfo: Any]],
              let status = frames.first?[.status] as? Int, status == SCFrameStatus.complete.rawValue,
              let image = sample.imageBuffer else { return }
        if task == "capture-check" {
            finished = true
            stream.stopCapture { error in exit(error == nil ? 0 : 1) }
            return
        }
        inspect(image, stamp())
    }
}

let app = NSApplication.shared
let delegate = Workspace()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
