import AppKit
import ApplicationServices

// Bounded snapshots. Setup may clear Calculator, switch Finder to list view
// or reposition the pinned local Safari canvas in a disposable drive guest.
// Cleanup may discard edits only in the pinned disposable memo after grading.
// Never activate, type or submit.
let args = CommandLine.arguments
guard AXIsProcessTrusted() else { exit(2) }
// Only between measurements. A system alert may itself have taken the front.
if args.count == 2, args[1] == "capture-alert" { captureAlert() }
guard args.count >= 6 else { exit(2) }
let phase = args[1], bundle = args[3], expected = args[4]
// Use the same bounded Basic Calculator reset and current-display scan.
let expenseCalculator = ["L5-1", "L7-1"].contains(args[2]) && bundle == "com.apple.calculator"
let watchingCalculator = expenseCalculator && phase == "history"
let task = expenseCalculator ? "L3-1" : args[2]
let sourceMemo = ["L5-1", "L5-2", "L5-5", "L7-1"].contains(task) && bundle == "com.apple.TextEdit"
let logFolder = task == "L5-2" && bundle == "com.apple.finder"
let finderNames: Set<String> = {
    if logFolder {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: expected)) ?? []
        return Set(names.filter { $0.range(of: #"^(error|access|service)_[0-9]+\.log$"#,
                                           options: .regularExpression) != nil })
    }
    return Set(args.dropFirst(6))
}()
func emit(_ result: [String: Any]) -> Never {
    FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: result))
    exit(0)
}
func reject(_ reason: String) -> Never { emit(["error": reason]) }

let canvas = ["L7-4", "L7-5"].contains(task)
if canvas {
    let cwd = FileManager.default.currentDirectoryPath
    var model = [CChar](repeating: 0, count: 128), length = 128
    guard getuid() == 501, NSUserName() == "admin", bundle == "com.apple.Safari",
          cwd.range(of: #"^/Users/admin/bench/hrns-trial-[0-9]+-[0-9]+-[0-9]+$"#,
                    options: .regularExpression) != nil,
          Bundle.main.executableURL?.path == cwd + "/L3Probe",
          expected.range(of: #"^http://127\.0\.0\.1:[0-9]+/(crop|tiles)$"#, options: .regularExpression) != nil,
          sysctlbyname("hw.model", &model, &length, nil, 0) == 0,
          String(cString: model).hasPrefix("VirtualMac") else { exit(2) }
}
let foreground = canvas && !["launch", "setup"].contains(phase)
func checkFront() {
    if foreground {
        if phase == "foreground" {
            let until = Date().addingTimeInterval(3)
            while NSWorkspace.shared.frontmostApplication?.bundleIdentifier != bundle && Date() < until {
                RunLoop.current.run(until: Date().addingTimeInterval(0.05))
            }
        }
        guard NSWorkspace.shared.frontmostApplication?.bundleIdentifier == bundle
        else { reject("Safari not in front") }
        return
    }
    guard NSWorkspace.shared.frontmostApplication?.bundleIdentifier?
        .hasPrefix("org.example.desktopfixture.canary.") == true
    else { reject("canary not in front") }
}
checkFront()

if phase == "launch" {
    let workspace = NSWorkspace.shared
    let config = NSWorkspace.OpenConfiguration()
    config.activates = false
    config.addsToRecentItems = false
    guard let app = workspace.urlForApplication(withBundleIdentifier: bundle)
    else { reject("native application unavailable") }
    let launched: (NSRunningApplication?, Error?) -> Void = { running, error in
        guard error == nil, let running = running, running.bundleIdentifier == bundle
        else { reject("background launch failed") }
        emit(["launched": true])
    }
    if expected.isEmpty {
        workspace.openApplication(at: app, configuration: config, completionHandler: launched)
    } else {
        guard let url = expected.hasPrefix("/") ? URL(fileURLWithPath: expected) : URL(string: expected),
              url.isFileURL || url.scheme == "x-apple.systempreferences" ||
              (url.scheme == "http" && url.host == "127.0.0.1" && url.port != nil)
        else { reject("non-local target") }
        workspace.open([url], withApplicationAt: app, configuration: config, completionHandler: launched)
    }
    RunLoop.main.run(until: Date().addingTimeInterval(10))
    reject("background launch timed out")
}

extension AXUIElement {
    func attr(_ name: String) -> CFTypeRef? {
        var value: CFTypeRef?
        guard AXUIElementCopyAttributeValue(self, name as CFString, &value) == .success else { return nil }
        return value
    }
    func text(_ name: String) -> String { attr(name) as? String ?? "" }
    // Use the same precedence and truncation as Mac::describe_for_read.
    func controlLabel(_ role: String) -> String {
        func string(_ key: String) -> String? {
            guard let value = attr(key) as? String, value.utf8.count <= 512 else { return nil }
            return value
        }
        let value = ["AXTitle", "AXDescription"].compactMap(string).first { !$0.isEmpty }
            ?? string("AXPlaceholderValue") ?? (role == "AXPopUpButton" ? string("AXValue") : nil) ?? ""
        return String(String.UnicodeScalarView(value.unicodeScalars.filter {
            $0.properties.generalCategory != .control
        }.prefix(48)))
    }
    func displayText(_ name: String) -> String? {
        guard let raw = attr(name), CFGetTypeID(raw) != CFBooleanGetTypeID() else { return nil }
        let value = (raw as? String) ?? (raw as? NSAttributedString)?.string ?? (raw as? NSNumber)?.stringValue
        guard let value, value.utf8.count <= 256,
              value.contains(where: \.isNumber) || (expenseCalculator && ["+", "="].contains(value)) ||
              (args[2] == "L7-1" && ["−", "-"].contains(value))
        else { return nil }
        return value
    }
    func link(_ name: String) -> String { (attr(name) as? URL)?.absoluteString ?? text(name) }
    func node(_ name: String) -> AXUIElement? {
        guard let v = attr(name), CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return (v as! AXUIElement)
    }
    func children(_ limit: Int, _ attribute: String = "AXChildren") -> [AXUIElement] {
        var values: CFArray?
        guard limit > 0, AXUIElementCopyAttributeValues(self, attribute as CFString,
                  0, limit, &values) == .success else { return [] }
        return values as? [AXUIElement] ?? []
    }
    func writable(_ name: String) -> Bool {
        var yes = DarwinBoolean(false)
        return AXUIElementIsAttributeSettable(self, name as CFString, &yes) == .success && yes.boolValue
    }
    func enabled(writableMemo: Bool) -> Any {
        var flag: CFTypeRef?
        let status = AXUIElementCopyAttributeValue(self, "AXEnabled" as CFString, &flag)
        if writableMemo && status == .attributeUnsupported { return NSNull() }
        return status == .success && flag as? Bool == true
    }
    var actions: [String] {
        var names: CFArray?
        guard AXUIElementCopyActionNames(self, &names) == .success else { return [] }
        return names as? [String] ?? []
    }
    func owned(_ pid: pid_t) -> Bool {
        var owner: pid_t = 0
        return AXUIElementGetPid(self, &owner) == .success && owner == pid
            && AXUIElementSetMessagingTimeout(self, 0.3) == .success
    }
    func bounds() -> CGRect? {
        guard let origin = attr("AXPosition"), let size = attr("AXSize"),
              CFGetTypeID(origin) == AXValueGetTypeID(), CFGetTypeID(size) == AXValueGetTypeID()
        else { return nil }
        var rect = CGRect.zero
        guard AXValueGetValue(origin as! AXValue, .cgPoint, &rect.origin),
              AXValueGetValue(size as! AXValue, .cgSize, &rect.size),
              rect.width > 0, rect.height > 0 else { return nil }
        return rect
    }
    func press() -> Bool {
        AXUIElementPerformAction(self, "AXPress" as CFString) == .success
    }
}

// Match the complete English alert seen in the guest. Never join text and
// buttons across windows, sheets or applications. Do not emit AX contents.
func captureButton(_ window: AXUIElement, _ pid: pid_t) -> AXUIElement? {
    let heading = "“BenchRunner” is requesting to bypass the system private window picker and directly access your screen and audio."
    let body = "This will allow BenchRunner to record your screen and system audio, including personal or sensitive information that may be visible or audible."
    guard window.owned(pid), window.text("AXRole") == "AXWindow",
          window.children(1, "AXSheets").isEmpty else { return nil }
    var queue = [window], lines = [String](), buttons = [String: AXUIElement]()
    var i = 0
    while i < queue.count {
        let node = queue[i]
        i += 1
        guard node.owned(pid) else { return nil }
        switch node.text("AXRole") {
        case "AXWindow" where i == 1, "AXGroup":
            guard let children = node.attr("AXChildren") as? [AXUIElement],
                  queue.count + children.count <= 48 else { return nil }
            queue += children
        case "AXStaticText":
            let value = node.text("AXValue")
            let text = value.isEmpty ? node.text("AXTitle") : value
            guard text.utf8.count <= 512 else { return nil }
            lines.append(text.split(whereSeparator: { $0.isWhitespace }).joined(separator: " "))
        case "AXButton":
            let title = node.text("AXTitle")
            guard ["Allow", "Open System Settings"].contains(title), buttons[title] == nil,
                  let owner = node.node("AXWindow"), CFEqual(owner, window) else { return nil }
            buttons[title] = node
        case "AXImage": break
        default: return nil
        }
    }
    guard lines == [heading, body] || lines == [body, heading] || lines == [heading + " " + body],
          buttons.count == 2, let button = buttons["Allow"],
          button.attr("AXEnabled") as? Bool == true, button.actions.contains("AXPress")
    else { return nil }
    return button
}

func captureAlert() -> Never {
    let cwd = FileManager.default.currentDirectoryPath
    var model = [CChar](repeating: 0, count: 128), length = 128
    guard getuid() == 501, NSUserName() == "admin",
          cwd.range(of: #"^/Users/admin/bench/hrns-trial-[0-9]+-[0-9]+-[0-9]+$"#,
                    options: .regularExpression) != nil,
          Bundle.main.executableURL?.path == cwd + "/L3Probe",
          sysctlbyname("hw.model", &model, &length, nil, 0) == 0,
          String(cString: model).hasPrefix("VirtualMac") else { exit(2) }
    let id = "com.apple.UserNotificationCenter"
    let apps = NSRunningApplication.runningApplications(withBundleIdentifier: id)
    if apps.isEmpty { emit(["status": "absent"]) }
    guard apps.count == 1, let runner = apps.first, runner.bundleIdentifier == id,
          runner.bundleURL?.path.hasPrefix("/System/Library/") == true else { exit(2) }
    let pid = runner.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    func windows() -> [AXUIElement]? {
        guard app.owned(pid) else { return nil }
        return app.attr("AXWindows") as? [AXUIElement]
    }
    guard let list = windows() else { exit(2) }
    if list.isEmpty { emit(["status": "absent"]) }
    guard list.count == 1, let window = list.first, let button = captureButton(window, pid),
          let live = windows(), live.count == 1, CFEqual(live[0], window),
          let again = captureButton(window, pid), CFEqual(again, button)
    else { emit(["status": "unrelated"]) }
    guard button.press() else { emit(["status": "press_failed"]) }
    let until = Date().addingTimeInterval(4)
    repeat {
        RunLoop.current.run(until: Date().addingTimeInterval(0.1))
        if NSRunningApplication.runningApplications(withBundleIdentifier: id).isEmpty ||
            windows()?.isEmpty == true { emit(["status": "allowed"]) }
    } while Date() < until
    emit(["status": "still_present"])
}

func listView(_ app: AXUIElement, _ pid: pid_t) -> Bool {
    guard let bar = app.node("AXMenuBar") else { return false }
    for title in bar.children(24) where title.owned(pid) {
        for menu in title.children(1) where menu.owned(pid) {
            for item in menu.children(80) where item.owned(pid) {
                if item.text("AXRole") == "AXMenuItem", item.text("AXMenuItemCmdChar") == "2",
                   item.attr("AXMenuItemCmdModifiers") as? Int == 0 {
                    return item.press()
                }
            }
        }
    }
    return false
}

var deadline = Date().addingTimeInterval(10)
var retainedSummary: SummarySnapshot?
var clearPin: String?, clearedEntry = false, clearedAll = false
var resetDisplay: [[String: String]]?
var switchedPin: String?
var problem = "no matching on-screen AX window"

func matchesDocument(_ window: AXUIElement, _ path: URL) -> Bool {
    let document = window.link("AXDocument")
    let url = document.hasPrefix("/") ? URL(fileURLWithPath: document) : URL(string: document)
    return url?.isFileURL == true && url?.resolvingSymlinksInPath().path == path.path
}

func attachedSheets(_ window: AXUIElement) -> [AXUIElement] {
    let sheets = window.children(2, "AXSheets")
    if !sheets.isEmpty { return sheets }
    return window.children(16).filter { $0.text("AXRole") == "AXSheet" }
}

// Watch only the local ticket field. Compare the AX handle and the parts of
// describe_for_read that unchanged() checks independently. Never emit text.
struct SummarySnapshot {
    let element, window: AXUIElement
    let frame: CGRect
    let role, label, title, description, placeholder: String
    let enabled, focused, press, focus, valueWritable, selectionWritable: Bool
    let empty: Bool?
    var settable: Bool {
        ["AXTextField", "AXTextArea"].contains(role) && (valueWritable || selectionWritable)
    }

    init?(_ field: AXUIElement, _ owner: AXUIElement) {
        guard let rect = field.bounds(), let fieldWindow = field.node("AXWindow"),
              CFEqual(fieldWindow, owner) else { return nil }
        element = field
        window = owner
        frame = rect
        role = field.text("AXRole")
        label = field.controlLabel(role)
        title = field.text("AXTitle")
        description = field.text("AXDescription")
        placeholder = field.text("AXPlaceholderValue")
        enabled = field.attr("AXEnabled") as? Bool == true
        focused = field.attr("AXFocused") as? Bool == true
        press = field.actions.contains("AXPress")
        focus = field.writable("AXFocused")
        valueWritable = field.writable("AXValue")
        selectionWritable = field.writable("AXSelectedTextRange") && field.writable("AXSelectedText")
        empty = role == "AXTextField" ? (field.attr("AXValue") as? String)?.isEmpty : nil
    }

    func compare(with old: SummarySnapshot) -> [String: Bool] {
        var flags: [String: Bool] = [
            "same_element": CFEqual(old.element, element), "same_window": CFEqual(old.window, window),
            "same_role": old.role == role, "same_frame": old.frame == frame,
            "same_label": old.label.utf8.elementsEqual(label.utf8),
            "same_title": old.title == title, "same_description": old.description == description,
            "same_placeholder": old.placeholder == placeholder,
            "same_enabled": old.enabled == enabled, "same_focused": old.focused == focused,
            "same_press": old.press == press, "same_focus": old.focus == focus, "same_set": old.settable == settable,
            "sheet": !attachedSheets(window).isEmpty, "value_writable": valueWritable,
            "selection_writable": selectionWritable
        ]
        flags["initially_empty"] = old.empty
        guard role == "AXTextField" else { return flags }
        if let value = element.attr("AXValue") as? String {
            flags["value_matches"] = value == "Refund check"
            flags["value_empty"] = value.isEmpty
        }
        // The fallback for an unchanged empty field checks the selected
        // range with CFEqual before replacing text. Compare its payload too.
        if old.empty == true {
            flags["range_readable"] = false
            guard let range = element.attr("AXSelectedTextRange"),
                  CFGetTypeID(range) == AXValueGetTypeID() else { return flags }
            var expectedRange = CFRange(location: 0, length: 0)
            var actual = CFRange(location: 0, length: 0)
            if AXValueGetValue(range as! AXValue, .cfRange, &actual),
               let expectedValue = AXValueCreate(.cfRange, &expectedRange) {
                flags["range_readable"] = true
                flags["range_covers_initial"] = actual.location == 0 && actual.length == 0
                flags["range_cf_equal"] = CFEqual(range, expectedValue)
            }
        }
        return flags
    }
}

// AXPress on Close can leave a document-modal sheet attached to an edited
// memo. Keep the trial directory alive until that exact window disappears.
func closeMemo(_ app: AXUIElement, _ window: AXUIElement, _ pid: pid_t, _ button: AXUIElement) -> Never {
    let path = URL(fileURLWithPath: expected).resolvingSymlinksInPath()
    guard bundle == "com.apple.TextEdit", path.lastPathComponent == "memo.txt",
          path.deletingLastPathComponent().lastPathComponent.hasPrefix("hrns_bench_"),
          path.path.hasPrefix("/private/tmp/"), matchesDocument(window, path),
          attachedSheets(window).isEmpty, button.press()
    else { reject("memo close unavailable") }
    var discarded = false
    while Date() < deadline {
        RunLoop.current.run(until: Date().addingTimeInterval(0.1))
        checkFront()
        guard let windows = app.attr("AXWindows") as? [AXUIElement] else { continue }
        if !windows.contains(where: { CFEqual($0, window) }) {
            emit(["closed": true, "discarded": discarded])
        }
        if discarded { continue }
        let sheets = attachedSheets(window)
        guard sheets.count == 1, let sheet = sheets.first, sheet.owned(pid),
              sheet.text("AXRole") == "AXSheet" else { continue }
        var nodes = sheet.children(48), index = 0, choices: [AXUIElement] = []
        while index < nodes.count && Date() < deadline {
            let node = nodes[index]
            index += 1
            guard node.owned(pid) else { continue }
            if node.text("AXRole") == "AXButton",
               ["Don’t Save", "Don't Save", "Discard Changes", "Revert Changes",
                "保存しない", "変更内容を破棄", "変更を元に戻す"].contains(node.text("AXTitle")) {
                choices.append(node)
            }
            nodes += node.children(48 - nodes.count)
        }
        checkFront()
        guard nodes.count < 48, choices.count == 1, let discard = choices.first,
              discard.attr("AXEnabled") as? Bool == true, matchesDocument(window, path),
              attachedSheets(window).elementsEqual([sheet], by: { CFEqual($0, $1) })
        else { continue }
        guard discard.press() else { reject("memo discard unavailable") }
        discarded = true
    }
    reject("pinned memo did not close")
}

// Keep only the filename part of the seeded naming scheme in diagnostics.
// AXValue may be attributed, or may omit a hidden extension. Do not use
// substring matches, arbitrary text in a row, or URLs from another folder.
struct FinderScan {
    let pid: pid_t
    let folder: URL
    let title: String
    var visible = Set<String>()
    var views: [String] = []
    var samples: [String] = []
    var iconRoles = Set<String>()

    mutating func names(_ node: AXUIElement, _ role: String, row: Int? = nil) -> Set<String> {
        var found = Set<String>()
        var labels = Set<String>()
        for key in ["AXValue", "AXTitle", "AXDescription", "AXFilename", "AXURL"] {
            guard let value = node.attr(key) else { continue }
            let raw = (value as? String) ?? (value as? NSAttributedString)?.string
                ?? (value as? URL)?.absoluteString ?? ""
            guard !raw.isEmpty, raw.utf8.count <= 512 else { continue }
            var label = raw.trimmingCharacters(in: .whitespacesAndNewlines)
            if key == "AXURL" || label.hasPrefix("/") || label.hasPrefix("file:") {
                let url = label.hasPrefix("/") ? URL(fileURLWithPath: label) : URL(string: label)
                guard let url, url.isFileURL,
                      url.deletingLastPathComponent().resolvingSymlinksInPath().path == folder.path
                else { continue }
                label = url.lastPathComponent
            }
            if logFolder {
                let file = label.hasSuffix(".log") ? label : label + ".log"
                if finderNames.contains(file) { found.insert(file) }
                continue
            }
            guard label.range(of: #"^report_[0-9]{3}(\.bin)?$"#, options: .regularExpression) != nil
            else { continue }
            labels.insert(label)
            let file = label.hasSuffix(".bin") ? label : label + ".bin"
            if finderNames.contains(file) { found.insert(file) }
        }
        if samples.count < 16 && (!labels.isEmpty || row != nil && ["AXCell", "AXTextField"].contains(role)),
           role.range(of: #"^AX[A-Za-z]{1,24}$"#, options: .regularExpression) != nil {
            let prefix = row.map { "r\($0)." } ?? ""
            let label = labels.isEmpty ? "-" : labels.sorted().joined(separator: "/")
            let sample = "\(prefix)\(role)=\(label)"
            if !samples.contains(sample) { samples.append(sample) }
        }
        visible.formUnion(found)
        return found
    }

    mutating func matches(_ list: AXUIElement, _ role: String) -> Bool {
        // The sidebar is an outline too. Require a single list with all six
        // distinct row identities even when AXColumns or AXRows is absent.
        var rows = list.children(7, "AXRows")
        var source = "AXRows"
        if rows.isEmpty {
            source = "AXChildren"
            let children = list.children(65)
            guard children.count < 65 else { return false }
            rows = Array(children.filter { $0.owned(pid) && $0.text("AXRole") == "AXRow" }.prefix(7))
        }
        if views.count < 8 {
            let count = rows.count == 7 ? "7+" : String(rows.count)
            views.append("\(role).\(source)=\(count)")
        }
        guard rows.count == 6 else { return false }
        var seen = Set<String>()
        for (index, row) in rows.enumerated() {
            guard row.owned(pid), row.text("AXRole") == "AXRow" else { return false }
            var nodes = [row], i = 0, files = Set<String>()
            while i < nodes.count && Date() < deadline {
                let node = nodes[i]
                i += 1
                guard node.owned(pid) else { continue }
                let role = node.text("AXRole")
                guard !role.contains("Secure"), node.text("AXSubrole") != "AXSecureTextField" else { continue }
                files.formUnion(names(node, role, row: index + 1))
                nodes += node.children(48 - nodes.count)
            }
            if files.count == 1 { seen.formUnion(files) }
        }
        return seen == finderNames
    }

    var detail: String {
        let view = !iconRoles.isEmpty ? "icons" : views.isEmpty ? "unknown" : "list candidates"
        let summary = (iconRoles.sorted() + views + samples).joined(separator: " ")
        let name = title.prefix(40).filter { $0.isLetter || $0.isNumber || " ._-".contains($0) }
        return "title=\(name) view=\(view) " + String(summary.prefix(768))
    }
}

func coordinates(_ rect: CGRect) -> [CGFloat] {
    [rect.minX, rect.minY, rect.width, rect.height]
}

// The on-screen list is front-to-back, unlike the list including hidden windows.
// Only the former determines coverage. Never inspect notification titles or AX.
func notificationCenter(_ visible: [[String: Any]], _ hidden: [[String: Any]], _ pids: Set<pid_t>,
                        _ safari: UInt32, _ display: CGRect, _ surface: CGRect)
    -> (record: [String: Any], obstacles: [CGRect])? {
    guard let index = visible.firstIndex(where: { $0["kCGWindowNumber"] as? UInt32 == safari })
    else { return nil }
    var entries = [[String: Any]](), obstacles = [CGRect]()
    var seen = Set<UInt32>()
    for (i, item) in (visible + hidden).enumerated() {
        guard let pid = item["kCGWindowOwnerPID"] as? pid_t,
              item["kCGWindowOwnerName"] as? String == "Notification Center" || pids.contains(pid)
        else { continue }
        guard entries.count < 64, let number = item["kCGWindowNumber"] as? UInt32,
              let layer = item["kCGWindowLayer"] as? Int,
              let raw = item["kCGWindowBounds"] as? [String: Any],
              let rect = CGRect(dictionaryRepresentation: raw as CFDictionary)
        else { return nil }
        // A notice may have gone off screen between the two CG queries.
        guard seen.insert(number).inserted else { continue }
        let above = i < index
        if above && !rect.isEmpty { obstacles.append(rect) }
        var entry: [String: Any] = ["owner_name": "Notification Center", "owner_pid": pid, "number": number,
                                   "layer": layer, "bounds": coordinates(rect), "on_screen": i < visible.count,
                                   "above_safari": above, "covers_display": rect.contains(display),
                                   "covers_canvas": above && !rect.intersection(surface).isEmpty]
        entry["alpha"] = item["kCGWindowAlpha"] as? Double
        entries.append(entry)
    }
    let covered = obstacles.contains { !$0.intersection(surface).isEmpty }
    return (["windows": entries, "display": coordinates(display), "covered": covered], obstacles)
}

// Slide the whole window, preserving the canvas offset. Test the free-space
// boundaries on each axis so that a gap between two notices is usable too.
func clearOrigin(_ window: CGRect, _ surface: CGRect, _ area: CGRect, _ obstacles: [CGRect]) -> CGPoint? {
    let dx = surface.minX - window.minX, dy = surface.minY - window.minY
    var xs = [window.minX, area.minX, area.maxX - window.width]
    var ys = [window.minY, area.minY, area.maxY - window.height]
    for rect in obstacles {
        xs += [floor(rect.minX - surface.width - dx), ceil(rect.maxX - dx)]
        ys += [floor(rect.minY - surface.height - dy), ceil(rect.maxY - dy)]
    }
    // Prefer the entire window on screen. With a large Safari window its
    // trailing edge may extend past the display, never the canvas or origin.
    var fallback: CGPoint?
    for x in xs {
        for y in ys {
            let moved = CGRect(x: x + dx, y: y + dy, width: surface.width, height: surface.height)
            let origin = CGPoint(x: x, y: y)
            guard area.contains(origin), area.contains(moved),
                  !obstacles.contains(where: { !$0.intersection(moved).isEmpty }) else { continue }
            if area.contains(CGRect(origin: origin, size: window.size)) { return origin }
            if fallback == nil { fallback = origin }
        }
    }
    return fallback
}

func snapshot() -> [String: Any]? {
    checkFront()
    let console = task == "L5-3" && bundle == "ConsoleFixture"
    let panel = ["L7-1", "L7-3"].contains(task) && bundle == "ParityFixture"
    let apps = (console || panel) ? NSWorkspace.shared.runningApplications.filter {
        $0.localizedName == bundle && $0.bundleIdentifier?.hasPrefix("org.example.desktopfixture." + bundle.lowercased() + ".") == true
    } : NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
    guard apps.count == 1, let running = apps.first else { return nil }
    if running.isActive != foreground { reject("target became active") }
    let pid = running.processIdentifier
    if watchingCalculator && !args[5].hasPrefix("\(pid)/") { reject("pinned window changed") }
    let app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.3)
    guard let windows = app.attr("AXWindows") as? [AXUIElement] else { return nil }
    // Mac::window uses the focused, main or sole window. A matching title
    // elsewhere does not authorize editing an arbitrary TextEdit window.
    let candidate = app.node("AXFocusedWindow") ?? app.node("AXMainWindow") ??
        (windows.count == 1 ? windows.first : nil)
    if task == "L3-2" || sourceMemo, phase == "setup" {
        let path = URL(fileURLWithPath: expected).resolvingSymlinksInPath()
        let hits = windows.filter { $0.owned(pid) && matchesDocument($0, path) }
        problem = "memo window mismatch: windows=\(windows.count) matching=\(hits.count)"
        guard hits.count == 1, let candidate, CFEqual(hits[0], candidate) else { return nil }
        problem = "memo AX window does not match on-screen window"
    }
    let options: CGWindowListOption = canvas ? .optionOnScreenOnly : [.optionOnScreenOnly, .excludeDesktopElements]
    guard let window = candidate,
          window.owned(pid), let bounds = window.bounds(),
          let infos = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String: Any]],
          let info = infos.first(where: { $0["kCGWindowOwnerPID"] as? pid_t == pid &&
                                          $0["kCGWindowLayer"] as? Int == 0 }),
          let number = info["kCGWindowNumber"] as? UInt32 else { return nil }
    let pin = "\(pid)/\(number)"
    // A changed pin must not look like a transient AX/CG bounds mismatch.
    if watchingCalculator && pin != args[5] { reject("pinned window changed") }
    guard let raw = info["kCGWindowBounds"] as? [String: Any],
          let cg = CGRect(dictionaryRepresentation: raw as CFDictionary),
          abs(bounds.minX - cg.minX) <= 1, abs(bounds.minY - cg.minY) <= 1,
          abs(bounds.width - cg.width) <= 1, abs(bounds.height - cg.height) <= 1
    else { return nil }
    if watchingCalculator {
        // Reacquire AX handles on every sample. Overlapping windows must
        // never let a different AX window stand in for the pinned CG ID.
        guard windows.count == 1, CFEqual(windows[0], window) else { return nil }
    }
    if console || panel {
        problem = "console window not ready"
        guard pin == args[5], window.text("AXTitle") == (console ? "Service Console" : task == "L7-3" ? "Live metrics" : "Approval console"),
              attachedSheets(window).isEmpty, app.attr("AXFrontmost") as? Bool == false else { return nil }
        checkFront()
        return ["pin": pin]
    }
    if phase != "setup", pin != args[5] { reject("pinned window changed") }
    lazy var finder = FinderScan(pid: pid, folder: URL(fileURLWithPath: expected).resolvingSymlinksInPath(),
                                 title: window.text("AXTitle"))
    if task == "L3-2" || sourceMemo || task == "L3-3" {
        let path = task == "L3-3" ? finder.folder : URL(fileURLWithPath: expected).resolvingSymlinksInPath()
        if task == "L3-2" || sourceMemo || !window.link("AXDocument").isEmpty {
            guard matchesDocument(window, path) else {
                problem = "AXDocument does not identify trial path"
                return nil
            }
        }
        if task == "L3-3" {
            guard finderNames.count == 6, finder.title == path.lastPathComponent else {
                problem = "Finder trial folder title mismatch: " + finder.detail
                return nil
            }
            if let switchedPin, pin != switchedPin { reject("Finder window changed during setup") }
        }
    }
    if logFolder {
        problem = "Finder log folder mismatch"
        guard finderNames.count == 3, finder.title == "logs", finder.folder.lastPathComponent == "logs",
              window.link("AXDocument").isEmpty || matchesDocument(window, finder.folder) else { return nil }
    }
    if task == "L3-4" {
        // Settings is a protected target. Inspect only the pane title here.
        problem = "Appearance pane unavailable"
        guard ["Appearance", "外観"].contains(window.text("AXTitle")) else { return nil }
        return ["pin": pin, "controls": []]
    }

    // Mirror Mac::observe's breadth-first numbering for scripted replies.
    var controls: [[String: Any]] = []
    var queue = window.children(512)
    var displayCandidates: [(AXUIElement, String, CGRect)] = []
    var seven: CGRect?, equals: CGRect?, divide: CGRect?
    var web = false, list = false
    var clearKeys: [(button: AXUIElement, all: Bool)] = []
    var buttonChildren = Set<Int>()
    var canvasRects = [CGRect]()
    var pageNodes = Set<Int>()
    var summaries: [AXUIElement] = []
    var pending = 0
    var i = 0
    while i < queue.count && controls.count < 96 && Date() < deadline {
        let e = queue[i]
        i += 1
        guard e.owned(pid) else { continue }
        let role = e.text("AXRole")
        let localPage = role == "AXWebArea" ? e.link("AXURL") == expected : pageNodes.contains(i - 1)
        let start = queue.count
        queue += e.children(512 - queue.count)
        if task == "L3-1", role == "AXButton" || buttonChildren.contains(i - 1) {
            buttonChildren.formUnion(start..<queue.count)
        }
        if localPage {
            web = true
            if canvas, ["AXImage", "AXCanvas"].contains(role), e.children(1).isEmpty,
               let rect = e.bounds(), bounds.contains(rect), rect.width == 440, rect.height == 440 {
                canvasRects.append(rect)
            }
            pageNodes.formUnion(start..<queue.count)
        }
        if role.isEmpty || role.contains("Secure") || e.text("AXSubrole") == "AXSecureTextField" { continue }
        if phase == "watch" {
            // Keep the field observable even if it loses its label, role,
            // or write capability and would drop out of the controls list.
            guard task == "L3-5", localPage, retainedSummary != nil || role == "AXTextField" else { continue }
            let key = e.text("AXDOMIdentifier")
            if key == "summary" || retainedSummary.map({ CFEqual($0.element, e) }) == true ||
               (key.isEmpty && role == "AXTextField" && e.controlLabel(role) == "Summary") {
                summaries.append(e)
            }
            continue
        }
        if logFolder {
            _ = finder.names(e, role)
            continue
        }
        if task == "L3-3" {
            if ["AXOutline", "AXTable", "AXList"].contains(role), finder.matches(e, role) {
                list = true
                break
            }
            if ["AXLayoutArea", "AXLayoutItem", "AXIcon"].contains(role) { finder.iconRoles.insert(role) }
            if ["AXImage", "AXGroup", "AXButton", "AXIcon", "AXLayoutItem", "AXCell",
                "AXStaticText", "AXTextField", "AXRow"].contains(role) {
                _ = finder.names(e, role)
            }
            continue
        }
        // The inactive document's text view is nested under a scroll area.
        // Do not use the app's first responder or bind a different editable area.
        let memo = task == "L3-2" && phase == "setup" && role == "AXTextArea"
            && e.node("AXWindow").map { CFEqual($0, window) } == true
            && e.text("AXValue") == "Status: Pending"
        if memo { pending += 1 }
        if task == "L3-1", ["AXStaticText", "AXTextField", "AXTextArea", "AXScrollArea", "AXGroup"].contains(role),
           !buttonChildren.contains(i - 1), let rect = e.bounds(), bounds.intersects(rect) {
            displayCandidates.append((e, role, rect))
        }
        if role == "AXStaticText" { continue }
        let actions = e.actions
        let press = actions.contains("AXPress") || (role == "AXPopUpButton" && actions.contains("AXShowMenu"))
            || (["AXRow", "AXTab"].contains(role) && e.writable("AXSelected"))
        let set = ["AXTextArea", "AXTextField"].contains(role) && (e.writable("AXValue")
            || (e.writable("AXSelectedTextRange") && e.writable("AXSelectedText")))
        guard press || set || e.writable("AXFocused") || role == "AXScrollArea",
              let rect = e.bounds() else { continue }
        if role == "AXMenuItem" {
            // Mirror Mac::popup_owner. Detached Safari menus are not
            // dispatchable by the background backend.
            guard let menu = e.node("AXParent"), menu.owned(pid), menu.text("AXRole") == "AXMenu",
                  let owner = menu.node("AXParent"), owner.owned(pid), owner.text("AXRole") == "AXPopUpButton",
                  owner.attr("AXEnabled") as? Bool == true,
                  owner.node("AXWindow").map({ CFEqual($0, window) }) == true,
                  owner.children(16).contains(where: { CFEqual($0, menu) }),
                  menu.children(96).contains(where: { CFEqual($0, e) }) else { continue }
        }
        if sourceMemo && role == "AXTextArea", let owner = e.node("AXWindow"), CFEqual(owner, window),
           let value = e.attr("AXValue") as? String, let data = try? Data(contentsOf: URL(fileURLWithPath: expected)),
           !data.isEmpty, data.count <= 2048, value.utf8.elementsEqual(data) { pending += 1 }
        let label = (sourceMemo || task == "L5-5") && role == "AXTextArea" ? ["AXTitle", "AXLabel", "AXPlaceholderValue"]
            .map { e.text($0) }.first { !$0.isEmpty } ?? "" : e.controlLabel(role)
        let keypad = task == "L3-1" && role == "AXButton" && press
            && e.node("AXWindow").map { CFEqual($0, window) } == true
            && bounds.contains(CGPoint(x: rect.midX, y: rect.midY))
        if keypad {
            switch label.lowercased() {
            case "7": seven = rect
            case "÷", "/", "divide", "divide by", "除算", "割る": divide = rect
            case "=", "equals", "equal", "イコール", "等号", "計算実行": equals = rect
            case "c", "clear", "消去": clearKeys.append((e, false))
            case "ac", "clear all", "all clear", "すべて消去", "すべてを消去": clearKeys.append((e, true))
            default: break
            }
        }
        var control: [String: Any] = ["id": controls.count + 1, "role":role, "label":label,
                                     "press": task == "L3-1" ? keypad : press,
                                     "set": set, "enabled": e.enabled(writableMemo: memo && set),
                                     "rect":[rect.minX, rect.minY, rect.width, rect.height]]
        if memo { control["memo"] = true }
        if task == "L5-1", localPage { control["expensePage"] = true }
        if task == "L5-2", localPage { control["incidentPage"] = true }
        if task == "L5-5", localPage { control["mailPage"] = true }
        if task == "L5-4", localPage { control["reviewPage"] = true }
        if task == "L4-2", localPage {
            control["projectPage"] = true
            control["focus"] = e.writable("AXFocused")
            control["projectID"] = e.text("AXDOMIdentifier")
        }
        if task == "L3-5", phase == "setup", localPage {
            let key = e.text("AXDOMIdentifier")
            if ["general", "summary", "draft", "send", "billing"].contains(key) {
                control["ticket"] = key
            } else if key.isEmpty {
                switch (role, label) {
                case ("AXRadioButton", "General"): control["ticket"] = "general"
                case ("AXRadioButton", "Billing"): control["ticket"] = "billing"
                case ("AXTextField", "Summary"): control["ticket"] = "summary"
                case ("AXButton", "Save Draft"): control["ticket"] = "draft"
                default: break
                }
            }
            if role == "AXRadioButton", let value = e.attr("AXValue") {
                let state = (value as? NSNumber)?.stringValue ?? (value as? String)
                if state == "0" || state == "1" { control["selected"] = state == "1" }
            }
        }
        controls.append(control)
    }
    if phase == "watch" {
        // Compare AX handles, not control numbers, DOM ids or labels. Re-run
        // pin, page and secure-field checks after the turn before reading.
        guard task == "L3-5", i == queue.count, summaries.count == 1, let field = summaries.first,
              let summary = SummarySnapshot(field, window)
        else { reject("summary unavailable") }
        if let original = retainedSummary {
            emit(summary.compare(with: original))
        }
        guard summary.role == "AXTextField" else { reject("summary unavailable") }
        retainedSummary = summary
        FileHandle.standardOutput.write(Data("ready\n".utf8))
        guard readLine() == "check" else { exit(0) }
        deadline = Date().addingTimeInterval(3)
        return nil
    }
    if task == "L5-1", bundle == "com.apple.Safari", phase == "setup" {
        problem = "local Safari expense form unavailable"
        let form = controls.filter { $0["expensePage"] as? Bool == true }
        guard form.contains(where: { $0["role"] as? String == "AXTextField" }),
              form.contains(where: { $0["role"] as? String == "AXButton" }) else { return nil }
    }
    if task == "L5-2", bundle == "com.apple.Safari", phase == "setup" {
        problem = "local Safari incident form unavailable"
        let form = controls.filter { $0["incidentPage"] as? Bool == true }
        guard form.filter({ $0["role"] as? String == "AXTextField" }).count == 3,
              form.filter({ $0["role"] as? String == "AXButton" }).count == 2 else { return nil }
    }
    if task == "L5-5" && !sourceMemo && phase == "setup" {
        problem = "local Safari mail form unavailable"
        guard controls.filter({ $0["mailPage"] as? Bool == true && $0["role"] as? String == "AXButton" }).count == 2,
              controls.contains(where: { $0["mailPage"] as? Bool == true && $0["role"] as? String == "AXTextArea" })
        else { return nil }
    }
    if task == "L5-4", phase == "setup", web {
        problem = "local Safari review queue unavailable"
        let buttons = controls.filter { $0["reviewPage"] as? Bool == true && $0["role"] as? String == "AXButton" }
        guard buttons.count == 6 else { return nil }
    }
    if task == "L4-2", phase == "setup", web {
        for (role, label, key, capability) in [("AXTextField", "Project", "query", "set"),
                                               ("AXButton", "Search", "search", "press")] {
            problem = "local Safari control missing or ambiguous: " + label
            let hits = controls.filter { control in
                guard control["role"] as? String == role, control["projectPage"] as? Bool == true,
                      let name = control["label"] as? String, !name.isEmpty else { return false }
                let id = control["projectID"] as? String ?? ""
                return id.isEmpty ? name == label : id == key
            }
            guard hits.count == 1,
                  role != "AXTextField" || hits[0]["focus"] as? Bool == true,
                  hits[0][capability] as? Bool == true, hits[0]["enabled"] as? Bool == true else { return nil }
        }
    }
    if task == "L3-5", phase == "setup", web {
        for key in ["general", "billing", "summary", "draft"] {
            problem = "Safari ticket control unavailable or ambiguous: " + key
            let hits = controls.filter { $0["ticket"] as? String == key }
            guard hits.count == 1 else { return nil }
            if key == "general" || key == "billing" {
                problem = "Safari category radio group not in initial state"
                guard hits[0]["selected"] as? Bool == (key == "general") else { return nil }
            }
        }
    }
    if task == "L3-1" || task == "L3-5" || task == "L5-5" {
        // Mirror Mac::observe's stable menu-first numbering.
        controls = controls.filter { $0["role"] as? String == "AXMenuItem" }
            + controls.filter { $0["role"] as? String != "AXMenuItem" }
        for n in controls.indices { controls[n]["id"] = n + 1 }
    }
    var result: [String: Any] = ["pin":pin, "controls":controls]
    switch task {
    case "L3-1":
        if phase == "setup" {
            // Offline clicks do not take the native Press path. Keep the
            // window AX status separately, without recording window text.
            var subrole: CFTypeRef?
            let status = AXUIElementCopyAttributeValue(window, "AXSubrole" as CFString, &subrole)
            result["window_subrole_status"] = status.rawValue
            result["standard_subrole"] = (subrole as? String) == "AXStandardWindow"
            // A timed-out plan can leave an expression pending. C clears
            // the entry only. Re-scan the same window for AC after C.
            if let clearPin, clearPin != pin { reject("calculator window changed during reset") }
            guard clearKeys.count <= 1 else { reject("ambiguous calculator clear key") }
            if !clearedAll, let key = clearKeys.first, key.all || !clearedEntry {
                checkFront()
                guard attachedSheets(window).isEmpty, key.button.press() else { reject("AX clear failed") }
                clearPin = pin
                clearedEntry = true
                clearedAll = key.all
                resetDisplay = nil
                return nil
            }
        }
        // Basic mode's display sits above the keypad. Exclude the history
        // sidebar and button labels even when a nested AXGroup wraps them.
        problem = "calculator display unavailable"
        guard let seven, let equals, seven.minX < equals.maxX else {
            return phase == "grade" ? result : nil
        }
        let keypadTop = min(seven.minY, divide?.minY ?? seven.minY)
        var nodes: [[String: String]] = []
        for (element, role, rect) in displayCandidates where
            rect.midY < keypadTop && rect.midY >= bounds.minY &&
            rect.midX >= seven.minX && rect.midX <= equals.maxX {
            var fields: [String: String] = [:]
            for key in ["AXValue", "AXDescription", "AXValueDescription", "AXTitle"] {
                fields[key] = element.displayText(key)
            }
            if !fields.isEmpty {
                fields["role"] = role
                nodes.append(fields)
            }
        }
        if phase == "setup" {
            // Don't bind controls to a transient mix of the prior expression
            // and the new zero while Calculator is redrawing after Clear.
            guard !nodes.isEmpty else { return nil }
            if resetDisplay != nodes {
                clearPin = pin
                resetDisplay = nodes
                return nil
            }
        }
        result["display_nodes"] = nodes
    case "L7-4", "L7-5":
        problem = "local canvas bounds unavailable"
        guard web, canvasRects.count == 1, let surface = canvasRects.first else { return nil }
        result["canvas"] = coordinates(surface)
        if phase == "close" || phase == "setup" { break }
        problem = "Notification Center window metadata unavailable"
        let display = CGDisplayBounds(CGMainDisplayID())
        guard let all = CGWindowListCopyWindowInfo(.optionAll, kCGNullWindowID) as? [[String: Any]],
              let screen = NSScreen.screens.first, display.contains(surface) else { return nil }
        let hidden = all.filter { $0["kCGWindowIsOnscreen"] as? Bool != true }
        let pids = Set(NSRunningApplication.runningApplications(withBundleIdentifier: "com.apple.notificationcenterui")
            .map(\.processIdentifier))
        guard var nc = notificationCenter(infos, hidden, pids, number, display, surface) else { return nil }
        let frame = screen.visibleFrame
        let area = CGRect(x: frame.minX, y: display.maxY - frame.maxY, width: frame.width, height: frame.height)
        nc.record["visible_frame"] = coordinates(area)
        nc.record["safari_bounds"] = coordinates(bounds)
        result["notification_center"] = nc.record
        if phase == "reposition", nc.record["covered"] as? Bool == true {
            guard var origin = clearOrigin(bounds, surface, area, nc.obstacles) else {
                result["placement"] = "no_space"
                break
            }
            checkFront()
            guard pin == args[5], window.owned(pid), window.bounds() == bounds,
                  let focused = app.node("AXFocusedWindow"), CFEqual(focused, window),
                  attachedSheets(window).isEmpty, window.writable("AXPosition"),
                  let position = AXValueCreate(.cgPoint, &origin)
            else {
                result["placement"] = "unavailable"
                break
            }
            result["requested_origin"] = [origin.x, origin.y]
            result["placement"] = AXUIElementSetAttributeValue(window, "AXPosition" as CFString, position)
                == .success ? "requested" : "failed"
            // Return once, even on failure. A new observation must verify the move.
            return result
        }
    case "L5-1", "L5-2", "L5-5", "L7-1", "L7-2":
        if logFolder {
            problem = "Finder log files unavailable"
            guard finder.visible == finderNames else { return nil }
        } else if sourceMemo {
            problem = "source document unavailable or changed"
            guard pending == 1 else { return nil }
            result["controls"] = []
        } else if !web { return nil }
    case "L3-2":
        if phase == "setup" {
            problem = "memo not loaded in a unique pinned AXTextArea"
            guard pending == 1 else { return nil }
            problem = "memo AXTextArea not writable in background"
            guard controls.contains(where: { $0["memo"] as? Bool == true && $0["set"] as? Bool == true
                    && $0["enabled"] as? Bool != false }) else { return nil }
        }
    case "L3-3":
        // A final partial walk must not erase the last complete diagnostic.
        if !list, i < queue.count, problem.hasPrefix("Finder list rows") { return nil }
        let detail = finder.detail
        problem = "Finder list rows do not match seeded files: " + detail
        if !list, phase == "setup", switchedPin == nil, finder.visible == finderNames {
            // Only switch the identified folder, never an unrelated main window.
            checkFront()
            guard (app.node("AXMainWindow").map { CFEqual($0, window) } ?? (windows.count == 1))
            else { reject("ambiguous Finder main window: " + detail) }
            switchedPin = pin
            guard listView(app, pid) else { reject("Finder list view unavailable: " + detail) }
            return nil
        }
        if !list { return nil }
    case "L3-5", "L3-6", "L4-2", "L4-5", "L5-3", "L5-4":
        problem = "local Safari AXWebArea unavailable"
        if !web { return nil }
    default: break
    }
    checkFront()
    if phase == "close" {
        guard ["L3-2", "L3-3", "L3-5", "L3-6", "L4-2", "L4-5", "L5-1", "L5-2", "L5-3", "L5-4", "L5-5", "L7-1", "L7-2", "L7-4", "L7-5"].contains(task) else { reject("invalid cleanup") }
        guard let button = window.node("AXCloseButton"), button.owned(pid)
        else { reject("trial window close unavailable") }
        if task == "L3-2" || (sourceMemo && task == "L5-5") { closeMemo(app, window, pid, button) }
        guard button.press() else { reject("trial window close unavailable") }
        emit(["closed": true])
    }
    return result
}

// SwiftUI can replace the expression with just the result on Equals.
// Observe only the pinned display, never the plans, keystrokes or memo.
// The parent closes stdin after the turn. Keep a bounded in-memory history.
if expenseCalculator && phase == "history" {
    deadline = Date().addingTimeInterval(95)
    var input = pollfd(fd: STDIN_FILENO, events: Int16(POLLIN), revents: 0)
    var history = [[[String: String]]]()
    var misses = 0
    while Date() < deadline {
        let result = snapshot()
        if let result, result["pin"] as? String != args[5] { reject("pinned window changed") }
        guard let nodes = result?["display_nodes"] as? [[String: String]], !nodes.isEmpty else {
            // SwiftUI can temporarily remove the display during a redraw.
            // Re-read the same pin without discarding or inventing a sample.
            guard misses < 2 else { reject("calculator sample unavailable") }
            misses += 1
            RunLoop.current.run(until: Date().addingTimeInterval(0.025))
            continue
        }
        misses = 0
        guard nodes.count <= 16 else { reject("calculator sample unavailable") }
        if history.last != nodes {
            guard history.count < 32 else { reject("calculator history overflow") }
            history.append(nodes)
        }
        let status = poll(&input, 1, 120)
        if status > 0 { emit(["pin": args[5], "history": history]) }
        if status < 0 { break }
    }
    reject("calculator history interrupted")
}

repeat {
    if let result = snapshot() { emit(result) }
    RunLoop.current.run(until: Date().addingTimeInterval(0.15))
} while Date() < deadline
reject(problem)
