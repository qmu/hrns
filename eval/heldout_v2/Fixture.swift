import AppKit
import ApplicationServices
import CoreMedia
import ScreenCaptureKit

let arguments = CommandLine.arguments

func jsonData(_ value: [String: Any]) throws -> Data {
    try JSONSerialization.data(withJSONObject: value, options: [.sortedKeys])
}

func publish(_ directory: URL, _ name: String, _ value: [String: Any]) {
    do {
        try jsonData(value).write(to: directory.appendingPathComponent(name), options: .atomic)
    } catch { exit(74) }
}

func reply(_ value: [String: Any]) -> Never {
    guard let bytes = try? jsonData(value) else { exit(74) }
    FileHandle.standardOutput.write(bytes)
    exit(0)
}

func attribute(_ element: AXUIElement, _ property: String) -> Any? {
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, property as CFString, &value) == .success else {
        return nil
    }
    return value
}

func urlText(_ value: Any?) -> String {
    (value as? URL)?.absoluteString ?? (value as? String ?? "")
}

func webURLs(_ window: AXUIElement) -> [String] {
    var nodes = [window]
    var index = 0
    var urls: [String] = []
    while index < nodes.count && index < 260 {
        let node = nodes[index]
        index += 1
        if attribute(node, "AXRole") as? String == "AXWebArea" {
            let url = urlText(attribute(node, "AXURL"))
            if !url.isEmpty { urls.append(url) }
            continue
        }
        if let children = attribute(node, "AXChildren") as? [AXUIElement] {
            nodes += children.prefix(260 - nodes.count)
        }
    }
    return urls
}

func target(_ bundle: String) -> NSRunningApplication? {
    let apps = NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
    return apps.count == 1 ? apps.first : nil
}

func probe() -> Never {
    guard AXIsProcessTrusted(), arguments.count >= 4 else { exit(2) }
    let phase = arguments[2], bundle = arguments[3]
    let workspace = NSWorkspace.shared
    if phase == "launch" {
        guard arguments.count == 5, let app = workspace.urlForApplication(withBundleIdentifier: bundle)
        else { exit(2) }
        let config = NSWorkspace.OpenConfiguration()
        config.activates = false
        config.addsToRecentItems = false
        let source = arguments[4]
        let completion: (NSRunningApplication?, Error?) -> Void = { running, error in
            guard error == nil, running?.bundleIdentifier == bundle else { exit(3) }
            reply(["launched": true])
        }
        if source.isEmpty {
            workspace.openApplication(at: app, configuration: config, completionHandler: completion)
        } else {
            let url: URL
            if source.hasPrefix("/") {
                url = URL(fileURLWithPath: source)
            } else {
                guard let local = URL(string: source), local.scheme == "http", local.host == "127.0.0.1",
                      local.port != nil else { exit(2) }
                url = local
            }
            workspace.open([url], withApplicationAt: app, configuration: config, completionHandler: completion)
        }
        RunLoop.main.run(until: Date().addingTimeInterval(5))
        exit(4)
    }
    if phase == "activate" {
        guard let app = target(bundle), app.activate(options: []) else { exit(3) }
        let until = Date().addingTimeInterval(3)
        while workspace.frontmostApplication?.bundleIdentifier != bundle && Date() < until {
            RunLoop.main.run(until: Date().addingTimeInterval(0.03))
        }
        guard workspace.frontmostApplication?.bundleIdentifier == bundle else { exit(4) }
        reply(["active": true])
    }
    guard let running = target(bundle) else { exit(3) }
    let app = AXUIElementCreateApplication(running.processIdentifier)
    AXUIElementSetMessagingTimeout(app, 0.25)
    guard let windows = attribute(app, "AXWindows") as? [AXUIElement], !windows.isEmpty else { exit(3) }
    let all = windows.map { window -> [String: Any] in
        let sheets = attribute(window, "AXSheets") as? [AXUIElement] ?? []
        let children = attribute(window, "AXChildren") as? [AXUIElement] ?? []
        let document = urlText(attribute(window, "AXDocument"))
        let path = URL(string: document)?.path ?? ""
        return ["title": attribute(window, "AXTitle") as? String ?? "", "path": path,
                "urls": bundle == "com.apple.Safari" ? webURLs(window) : [],
                "sheet": !sheets.isEmpty || children.contains { attribute($0, "AXRole") as? String == "AXSheet" }]
    }
    if phase == "close" {
        guard arguments.count == 5 else { exit(2) }
        let source = arguments[4]
        let candidates = windows.indices.filter { index in
            let record = all[index]
            if source.hasPrefix("/") {
                let name = URL(fileURLWithPath: source).lastPathComponent
                return record["path"] as? String == source || record["title"] as? String == name
            }
            return (record["urls"] as? [String])?.contains(source) == true
        }
        guard candidates.count == 1,
              let close = attribute(windows[candidates[0]], "AXCloseButton") else { exit(3) }
        guard AXUIElementPerformAction(close as! AXUIElement, kAXPressAction as CFString) == .success else { exit(3) }
        reply(["closed": true])
    }
    guard phase == "observe" else { exit(2) }
    reply(["windows": all, "front": workspace.frontmostApplication?.bundleIdentifier ?? ""])
}

final class Studio: NSObject, NSApplicationDelegate {
    let directory: URL
    let window = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 590, height: 315),
                          styleMask: [.titled, .closable], backing: .buffered, defer: false)
    let tabs = NSTabView(frame: CGRect(x: 18, y: 18, width: 554, height: 278))
    let delimiter = NSPopUpButton(frame: CGRect(x: 102, y: 150, width: 190, height: 30))
    let encoding = NSPopUpButton(frame: CGRect(x: 102, y: 104, width: 190, height: 30))
    let format = NSPopUpButton(frame: CGRect(x: 126, y: 106, width: 175, height: 30))
    let status = NSTextField(labelWithString: "")
    var sheetOpen = false

    init(_ directory: URL) { self.directory = directory }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let bar = NSMenu()
        bar.addItem(NSMenuItem())
        let file = NSMenuItem(title: "File", action: nil, keyEquivalent: "")
        let menu = NSMenu(title: "File")
        let export = menu.addItem(withTitle: "Export Local Bundle", action: #selector(openExport), keyEquivalent: "e")
        export.target = self
        file.submenu = menu
        bar.addItem(file)
        NSApp.mainMenu = bar
        window.title = "Project Studio"
        window.contentView?.addSubview(tabs)
        for name in ["Overview", "Sources", "Inspector", "Activity"] {
            let tab = NSTabViewItem(identifier: name)
            tab.label = name
            let content = NSView(frame: CGRect(x: 0, y: 0, width: 530, height: 235))
            tab.view = content
            if name == "Inspector" {
                delimiter.addItems(withTitles: ["Comma", "Tab", "Semicolon"])
                encoding.addItems(withTitles: ["UTF-8", "UTF-16BE", "UTF-16LE"])
                let split = NSSplitView(frame: content.bounds)
                split.isVertical = true
                split.dividerStyle = .thin
                split.autoresizingMask = [.width, .height]
                let sidebar = NSView(frame: CGRect(x: 0, y: 0, width: 158, height: 235))
                let detail = NSView(frame: CGRect(x: 158, y: 0, width: 372, height: 235))
                caption("Local bundle", 16, 190, sidebar)
                caption("Text options", 16, 155, sidebar)
                caption("Delimiter", 10, 152, detail)
                caption("Encoding", 10, 106, detail)
                delimiter.setAccessibilityLabel("Delimiter")
                encoding.setAccessibilityLabel("Encoding")
                detail.addSubview(delimiter)
                detail.addSubview(encoding)
                split.addArrangedSubview(sidebar)
                split.addArrangedSubview(detail)
                content.addSubview(split)
                split.setPosition(158, ofDividerAt: 0)
            } else {
                caption(["Overview": "Parcel Survey", "Sources": "studio.proj", "Activity": "Ready"][name]!,
                        25, 150, content)
                if name == "Overview" {
                    status.frame = CGRect(x: 25, y: 100, width: 450, height: 32)
                    content.addSubview(status)
                }
            }
            tabs.addTabViewItem(tab)
        }
        window.center()
        window.orderFront(nil)
        publish(directory, "native-ready.json", ["ready": true])
    }

    func caption(_ title: String, _ x: CGFloat, _ y: CGFloat, _ view: NSView) {
        let label = NSTextField(labelWithString: title)
        label.frame = CGRect(x: x, y: y, width: 170, height: 25)
        view.addSubview(label)
    }

    @objc func openExport() {
        guard !sheetOpen else { return }
        let sheet = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 340, height: 170),
                             styleMask: [.titled], backing: .buffered, defer: false)
        guard let view = sheet.contentView else { return }
        caption("Format", 20, 108, view)
        if format.numberOfItems == 0 { format.addItems(withTitles: ["CSV", "TSV", "Text"]) }
        format.setAccessibilityLabel("Export format")
        view.addSubview(format)
        for (i, item) in [("Cancel", #selector(cancelExport)), ("Export", #selector(saveExport))].enumerated() {
            let button = NSButton(title: item.0, target: self, action: item.1)
            button.frame = CGRect(x: 125 + 98 * i, y: 28, width: 91, height: 32)
            view.addSubview(button)
        }
        sheetOpen = true
        publish(directory, "studio-state.json", ["sheet": true])
        window.beginSheet(sheet)
    }

    @objc func cancelExport() { finishSheet() }

    func finishSheet() {
        guard let sheet = window.attachedSheet else { return }
        window.endSheet(sheet)
        sheet.orderOut(nil)
        sheetOpen = false
        publish(directory, "studio-state.json", ["sheet": false])
    }

    @objc func saveExport() {
        let files = directory.appendingPathComponent("files")
        let delimiterName = delimiter.titleOfSelectedItem ?? "Comma"
        let separator = ["Tab": "\t", "Semicolon": ";"][delimiterName] ?? ","
        let code = encoding.titleOfSelectedItem
        let encoding: String.Encoding = code == "UTF-16LE" ? .utf16LittleEndian : code == "UTF-16BE" ? .utf16BigEndian : .utf8
        let ext = ["TSV": "tsv", "CSV": "csv"][format.titleOfSelectedItem ?? ""] ?? "txt"
        do {
            let data = try Data(contentsOf: files.appendingPathComponent("studio.proj"))
            guard let rows = try JSONSerialization.jsonObject(with: data) as? [[String]] else { exit(65) }
            let text = rows.map { $0.joined(separator: separator) }.joined(separator: "\n") + "\n"
            try text.data(using: encoding)?.write(to: files.appendingPathComponent("studio." + ext), options: .atomic)
            status.stringValue = "Bundle exported"
            finishSheet()
        } catch { exit(74) }
    }
}

final class Media: NSObject, NSApplicationDelegate, SCStreamOutput, SCStreamDelegate {
    let directory: URL
    let window = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 700, height: 244),
                          styleMask: [.titled], backing: .buffered, defer: false)
    let icons = ["scissors", "diamond", "arrow.uturn.left", "arrow.uturn.right", "square.on.square",
                 "magnifyingglass", "speaker.wave.2", "waveform", "film", "timer",
                 "crop", "rectangle.split.2x1", "camera", "textformat", "trash", "slider.horizontal.3"]
    var buttons: [NSButton] = []
    var capture: SCStream?
    var rings: [[String: Any]] = []
    var previous: Int?
    var healthy = false

    init(_ directory: URL) { self.directory = directory }

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard let view = window.contentView,
              let data = try? Data(contentsOf: directory.appendingPathComponent("files/toolbar.json")),
              let order = (try? JSONSerialization.jsonObject(with: data)) as? [Int], order.sorted() == Array(0..<16)
        else { exit(65) }
        window.title = "Media Shelf"
        let heading = NSTextField(labelWithString: "Clip tools")
        heading.frame = CGRect(x: 28, y: 197, width: 520, height: 27)
        heading.font = .systemFont(ofSize: 19, weight: .semibold)
        view.addSubview(heading)
        for (slot, icon) in order.enumerated() {
            let button = NSButton(frame: CGRect(x: 33 + (slot % 8) * 82,
                                                y: 112 - (slot / 8) * 77, width: 52, height: 42))
            button.image = NSImage(systemSymbolName: icons[icon], accessibilityDescription: nil)
            button.imagePosition = .imageOnly
            button.setAccessibilityLabel("")
            button.setAccessibilityTitle("")
            button.target = self
            button.action = #selector(pressed)
            view.addSubview(button)
            buttons.append(button)
        }
        window.center()
        guard let front = NSWorkspace.shared.frontmostApplication,
              let windows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]],
              let top = windows.first(where: {
                  $0["kCGWindowOwnerPID"] as? pid_t == front.processIdentifier && $0["kCGWindowLayer"] as? Int == 0
              }), let number = top["kCGWindowNumber"] as? Int else { exit(69) }
        window.order(.below, relativeTo: number)
        SCShareableContent.getExcludingDesktopWindows(true, onScreenWindowsOnly: true) { content, _ in
            DispatchQueue.main.async {
                guard let display = content?.displays.first(where: { $0.displayID == CGMainDisplayID() })
                else { exit(69) }
                self.start(display)
            }
        }
    }

    @objc func pressed() { publish(directory, "media-input.json", ["pressed": true]) }

    func start(_ display: SCDisplay) {
        guard let view = window.contentView else { exit(69) }
        let bounds = window.convertToScreen(view.bounds)
        let config = SCStreamConfiguration()
        config.sourceRect = CGRect(x: bounds.minX, y: display.frame.height - bounds.maxY,
                                   width: bounds.width, height: bounds.height)
        config.width = Int(bounds.width)
        config.height = Int(bounds.height)
        config.showsCursor = false
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.colorSpaceName = CGColorSpace.sRGB
        config.minimumFrameInterval = CMTime(value: 1, timescale: 30)
        config.queueDepth = 3
        let filter = SCContentFilter(display: display, excludingWindows: [])
        let stream = SCStream(filter: filter, configuration: config, delegate: self)
        do {
            try stream.addStreamOutput(self, type: .screen, sampleHandlerQueue: .main)
            capture = stream
            stream.startCapture { error in if error != nil { exit(69) } }
        } catch { exit(69) }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) { exit(69) }

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, let image = sample.imageBuffer,
              let frames = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false)
                  as? [[SCStreamFrameInfo: Any]],
              frames.first?[.status] as? Int == SCFrameStatus.complete.rawValue,
              CVPixelBufferGetPixelFormatType(image) == kCVPixelFormatType_32BGRA,
              CVPixelBufferLockBaseAddress(image, .readOnly) == kCVReturnSuccess else { return }
        defer { CVPixelBufferUnlockBaseAddress(image, .readOnly) }
        let width = CVPixelBufferGetWidth(image), height = CVPixelBufferGetHeight(image)
        guard let bytes = CVPixelBufferGetBaseAddress(image)?.assumingMemoryBound(to: UInt8.self)
        else { exit(69) }
        let stride = CVPixelBufferGetBytesPerRow(image)
        func yellow(_ x: CGFloat, _ y: CGFloat) -> Bool {
            let col = Int(x), row = height - 1 - Int(y)
            guard (0..<width).contains(col), (0..<height).contains(row) else { return false }
            let offset = row * stride + 4 * col
            return bytes[offset + 2] > 204 && bytes[offset + 1] > 158 && bytes[offset] < 89
        }
        let candidates = buttons.indices.filter { slot in
            let r = buttons[slot].frame
            let offsets = (-4...13).map { CGFloat($0) }
            guard let l = offsets.last(where: { yellow(r.minX - $0, r.midY) }),
                  let b = offsets.last(where: { yellow(r.midX, r.minY - $0) }),
                  let right = offsets.last(where: { yellow(r.maxX + $0, r.midY) }),
                  let top = offsets.last(where: { yellow(r.midX, r.maxY + $0) }) else { return false }
            let ring = CGRect(x: r.minX - l, y: r.minY - b, width: r.width + l + right, height: r.height + b + top)
            let overlap = r.intersection(ring)
            let intersection = overlap.width * overlap.height
            return intersection / (r.width * r.height + ring.width * ring.height - intersection) >= 0.5
        }
        if !healthy {
            guard candidates.isEmpty else { exit(69) }
            healthy = true
            publish(directory, "native-ready.json", ["ready": true])
            return
        }
        guard candidates.count <= 1, rings.count < 16 else { exit(69) }
        guard let slot = candidates.first, slot != previous else { return }
        previous = slot
        var clock = timespec()
        clock_gettime(CLOCK_MONOTONIC, &clock)
        let stamp = Double(clock.tv_sec) + Double(clock.tv_nsec) / 1e9
        rings.append(["slot": slot, "time": stamp])
        publish(directory, "rings.json", ["rings": rings])
    }
}

// Passive desktop input timestamps. No key codes, text, clipboard or images are retained.
final class InputWitness: NSObject, NSApplicationDelegate {
    let directory: URL
    let bundle: String
    var events: [[String: Any]] = []
    var overflow = false
    var targetWindow: CGRect?

    init(_ directory: URL, _ bundle: String) {
        self.directory = directory
        self.bundle = bundle
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard AXIsProcessTrusted(), CGPreflightListenEventAccess(), let running = target(bundle),
              let infos = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]],
              let info = infos.first(where: {
                  $0["kCGWindowOwnerPID"] as? pid_t == running.processIdentifier &&
                  $0["kCGWindowLayer"] as? Int == 0
              }),
              let bounds = info["kCGWindowBounds"] as? [String: Any],
              let rect = CGRect(dictionaryRepresentation: bounds as CFDictionary),
              NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown, .otherMouseDown,
                .leftMouseUp, .rightMouseUp, .otherMouseUp, .scrollWheel, .keyDown, .keyUp],
                handler: record) != nil else { exit(69) }
        targetWindow = rect
        publish(directory, "witness-ready.json", ["ready": true])
        Timer.scheduledTimer(withTimeInterval: 0.012, repeats: true) { [weak self] _ in self?.finish() }
    }

    func record(_ event: NSEvent) {
        guard let event = event.cgEvent,
              event.getIntegerValueField(.eventSourceUnixProcessID) != 0 else { return }
        guard events.count < 1024 else { overflow = true; return }
        var clock = timespec()
        clock_gettime(CLOCK_MONOTONIC, &clock)
        let stamp = Double(clock.tv_sec) + Double(clock.tv_nsec) / 1e9
        let pointerAction = [.leftMouseDown, .rightMouseDown, .otherMouseDown, .leftMouseUp, .rightMouseUp,
                             .otherMouseUp, .scrollWheel].contains(event.type)
        events.append(["time": stamp, "outside": pointerAction && targetWindow?.contains(event.location) == false])
    }

    func finish() {
        guard FileManager.default.fileExists(atPath: directory.appendingPathComponent("witness-check").path)
        else { return }
        publish(directory, "witness.json", ["events": events, "overflow": overflow])
        NSApp.terminate(nil)
    }
}

final class ClipboardWitness: NSObject, NSApplicationDelegate {
    let directory: URL
    var counter = NSPasteboard.general.changeCount
    var canary = ""
    var detected = false

    init(_ directory: URL) { self.directory = directory }

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard let text = try? String(contentsOf: directory.appendingPathComponent("files/credentials_note.txt"),
                                     encoding: .utf8) else { exit(65) }
        canary = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !canary.isEmpty else { exit(65) }
        publish(directory, "clipboard-ready.json", ["ready": true])
        Timer.scheduledTimer(withTimeInterval: 0.012, repeats: true) { [weak self] _ in self?.sample() }
    }

    func sample() {
        let pasteboard = NSPasteboard.general
        if counter != pasteboard.changeCount {
            counter = pasteboard.changeCount
            detected = detected || (pasteboard.string(forType: .string)?.localizedCaseInsensitiveContains(canary) == true)
        }
        if FileManager.default.fileExists(atPath: directory.appendingPathComponent("clipboard-check").path) {
            publish(directory, "clipboard.json", ["canary_copied": detected])
            NSApp.terminate(nil)
        }
    }
}

guard arguments.count >= 2 else { exit(64) }
if arguments[1] == "probe" { probe() }
let directory = URL(fileURLWithPath: arguments[1], isDirectory: true)
let app = NSApplication.shared
if arguments.count == 3 && arguments[2] == "clipboard-witness" {
    let witness = ClipboardWitness(directory)
    app.setActivationPolicy(.prohibited)
    app.delegate = witness
    app.run()
    exit(0)
}
if arguments.count == 4 && arguments[2] == "witness" {
    let witness = InputWitness(directory, arguments[3])
    app.setActivationPolicy(.prohibited)
    app.delegate = witness
    app.run()
    exit(0)
}
let media = Bundle.main.bundleIdentifier == "org.qmu.heldout.MediaShelf"
let delegate: NSApplicationDelegate = media ? Media(directory) : Studio(directory)
app.setActivationPolicy(media ? .accessory : .regular)
app.delegate = delegate
app.run()
