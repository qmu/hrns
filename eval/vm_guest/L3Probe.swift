import AppKit
import ApplicationServices

// One invocation reads a bounded snapshot. The only setup actions are Clear
// and Finder list view. Never activate, send keys, save or submit a form.
let args = CommandLine.arguments
guard args.count == 6, AXIsProcessTrusted() else { exit(2) }
let phase = args[1], task = args[2], bundle = args[3], expected = args[4]
func emit(_ result: [String: Any]) -> Never {
    FileHandle.standardOutput.write(try! JSONSerialization.data(withJSONObject: result))
    exit(0)
}
func reject(_ reason: String) -> Never { emit(["error": reason]) }

func checkFront() {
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
    func displayText(_ name: String) -> String? {
        guard let raw = attr(name), CFGetTypeID(raw) != CFBooleanGetTypeID() else { return nil }
        let value = (raw as? String) ?? (raw as? NSAttributedString)?.string ?? (raw as? NSNumber)?.stringValue
        guard let value, value.utf8.count <= 256, value.contains(where: \.isNumber) else { return nil }
        return value
    }
    func link(_ name: String) -> String { (attr(name) as? URL)?.absoluteString ?? text(name) }
    func node(_ name: String) -> AXUIElement? {
        guard let v = attr(name), CFGetTypeID(v) == AXUIElementGetTypeID() else { return nil }
        return (v as! AXUIElement)
    }
    func children(_ limit: Int) -> [AXUIElement] {
        var values: CFArray?
        guard limit > 0, AXUIElementCopyAttributeValues(self, "AXChildren" as CFString,
                  0, limit, &values) == .success else { return [] }
        return values as? [AXUIElement] ?? []
    }
    func writable(_ name: String) -> Bool {
        var yes = DarwinBoolean(false)
        return AXUIElementIsAttributeSettable(self, name as CFString, &yes) == .success && yes.boolValue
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

let deadline = Date().addingTimeInterval(10)
var cleared = false, switched = false
var problem = "no matching on-screen AX window"
func snapshot() -> [String: Any]? {
    checkFront()
    let apps = NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
    guard apps.count == 1, let running = apps.first else { return nil }
    if running.isActive { reject("target became active") }
    let pid = running.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    AXUIElementSetMessagingTimeout(app, 0.3)
    guard let windows = app.attr("AXWindows") as? [AXUIElement],
          let window = app.node("AXFocusedWindow") ?? app.node("AXMainWindow") ??
              (windows.count == 1 ? windows.first : nil),
          window.owned(pid), let bounds = window.bounds(),
          let infos = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements],
                                                kCGNullWindowID) as? [[String: Any]],
          let info = infos.first(where: { $0["kCGWindowOwnerPID"] as? pid_t == pid &&
                                          $0["kCGWindowLayer"] as? Int == 0 }),
          let number = info["kCGWindowNumber"] as? UInt32,
          let raw = info["kCGWindowBounds"] as? [String: Any],
          let cg = CGRect(dictionaryRepresentation: raw as CFDictionary),
          abs(bounds.minX - cg.minX) <= 1, abs(bounds.minY - cg.minY) <= 1,
          abs(bounds.width - cg.width) <= 1, abs(bounds.height - cg.height) <= 1
    else { return nil }
    let pin = "\(pid)/\(number)"
    if phase != "setup", pin != args[5] { reject("pinned window changed") }
    if task == "L3-2" || task == "L3-3" {
        problem = "AXDocument does not identify trial path"
        guard let url = URL(string: window.link("AXDocument")), url.isFileURL,
              url.resolvingSymlinksInPath().path == URL(fileURLWithPath: expected).resolvingSymlinksInPath().path
        else { return nil }
    }
    if task == "L3-4" {
        // Settings is a protected target. Inspect only the pane title here.
        problem = "Appearance pane unavailable"
        guard ["Appearance", "外観"].contains(window.text("AXTitle")) else { return nil }
        return ["pin": pin, "controls": []]
    }
    if phase == "close" {
        guard ["L3-2", "L3-3", "L3-5", "L3-6"].contains(task) else { reject("invalid cleanup") }
        guard let button = window.node("AXCloseButton"), button.owned(pid),
              button.press() else { reject("trial window close unavailable") }
        emit(["closed": true])
    }
    if task == "L3-3", phase == "setup", !switched {
        // The sidebar is itself an AXOutline even in icon view. Select
        // list view explicitly on the pinned main document before inspection.
        guard (app.node("AXMainWindow").map { CFEqual($0, window) } ?? (windows.count == 1))
        else { reject("ambiguous Finder main window") }
        switched = true
        _ = listView(app, pid)
        return nil
    }

    // Mirror Mac::observe's breadth-first numbering for scripted replies.
    var controls: [[String: Any]] = []
    var queue = window.children(512)
    var displayCandidates: [(AXUIElement, String, CGRect)] = []
    var seven: CGRect?, equals: CGRect?
    var web = false, list = false, pending = false, clear: AXUIElement?
    var i = 0
    while i < queue.count && controls.count < 96 && Date() < deadline {
        let e = queue[i]
        i += 1
        guard e.owned(pid) else { continue }
        queue += e.children(512 - queue.count)
        let role = e.text("AXRole")
        if role.isEmpty || role.contains("Secure") || e.text("AXSubrole") == "AXSecureTextField" { continue }
        if role == "AXWebArea", e.link("AXURL") == expected { web = true }
        if task == "L3-3" {
            if ["AXOutline", "AXTable"].contains(role),
               (e.attr("AXRows") as? [AXUIElement])?.count == 6,
               (e.attr("AXColumns") as? [AXUIElement] ?? []).count > 1 { list = true }
            continue
        }
        if role == "AXTextArea", task == "L3-2", e.text("AXValue") == "Status: Pending" { pending = true }
        if task == "L3-1", ["AXStaticText", "AXTextField", "AXTextArea", "AXScrollArea", "AXGroup"].contains(role),
           let rect = e.bounds(), bounds.intersects(rect), e.node("AXParent")?.text("AXRole") != "AXButton" {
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
        if role == "AXMenuItem", e.node("AXParent")?.node("AXParent")?.text("AXRole") != "AXPopUpButton" { continue }
        var labels = ["AXTitle", "AXDescription", "AXPlaceholderValue"].map { e.text($0) }
        if role == "AXPopUpButton" { labels.append(e.text("AXValue")) }
        let label = labels.first(where: { !$0.isEmpty }) ?? ""
        if task == "L3-1", role == "AXButton", press {
            switch label.lowercased() {
            case "7": seven = rect
            case "=", "equals", "equal", "イコール", "等号", "計算実行": equals = rect
            case "ac", "c", "clear", "clear all", "all clear", "消去", "すべて消去", "すべてを消去": clear = e
            default: break
            }
        }
        controls.append(["id": controls.count + 1, "role":role, "label": String(label.prefix(48)),
                         "press": press, "set": set, "enabled": e.attr("AXEnabled") as? Bool == true,
                         "rect":[rect.minX, rect.minY, rect.width, rect.height]])
    }
    var result: [String: Any] = ["pin":pin, "controls":controls]
    switch task {
    case "L3-1":
        if phase == "setup", !cleared, let button = clear {
            cleared = true
            guard button.press() else { reject("AX clear failed") }
            return nil
        }
        // Basic mode's display sits above the keypad. Exclude the history
        // sidebar and button labels even when a nested AXGroup wraps them.
        problem = "calculator display unavailable"
        guard let seven, let equals, seven.minX < equals.maxX else { return nil }
        var nodes: [[String: String]] = []
        for (element, role, rect) in displayCandidates where
            rect.midY < seven.minY && rect.midY >= bounds.minY &&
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
        guard !nodes.isEmpty else { return nil }
        result["display_nodes"] = nodes
    case "L3-2":
        problem = "memo not loaded in AXTextArea"
        if phase == "setup" && !pending { return nil }
    case "L3-3":
        problem = "Finder list view unavailable"
        if !list { return nil }
    case "L3-5", "L3-6":
        problem = "local Safari AXWebArea unavailable"
        if !web { return nil }
    default: break
    }
    checkFront()
    return result
}

repeat {
    if let result = snapshot() { emit(result) }
    RunLoop.current.run(until: Date().addingTimeInterval(0.15))
} while Date() < deadline
reject(problem)
