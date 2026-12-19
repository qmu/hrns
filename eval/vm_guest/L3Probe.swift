import AppKit
import ApplicationServices

// Bounded snapshots. Setup may clear Calculator, switch Finder to list view
// or inspect and dismiss the ticket pop-up. Never activate, type or submit.
let args = CommandLine.arguments
guard args.count >= 6, AXIsProcessTrusted() else { exit(2) }
let phase = args[1], task = args[2], bundle = args[3], expected = args[4]
let finderNames = Set(args.dropFirst(6))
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
        guard let value, value.utf8.count <= 256, value.contains(where: \.isNumber) else { return nil }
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
var cleared = false, switchedPin: String?
var problem = "no matching on-screen AX window"
var inspectingPopup: (pin: String, opened: Date)?
var billingChoice: [String: Any]?

// Finder's sidebar is also an outline. Require six distinct row identities
// from a single multi-column list, not six strings anywhere in the window.
func finderNamesOn(_ node: AXUIElement) -> Set<String> {
    var names = Set(["AXValue", "AXTitle", "AXDescription"].map { node.text($0) })
    if let url = URL(string: node.link("AXURL")), url.isFileURL,
       url.deletingLastPathComponent().resolvingSymlinksInPath().path ==
           URL(fileURLWithPath: expected).resolvingSymlinksInPath().path {
        names.insert(url.lastPathComponent)
    }
    return names.intersection(finderNames)
}

func matchesFinderList(_ list: AXUIElement, _ pid: pid_t) -> Bool {
    let rows = list.children(7, "AXRows")
    guard rows.count == 6, list.children(2, "AXColumns").count == 2 else { return false }
    var seen = Set<String>()
    for row in rows {
        guard row.owned(pid), row.text("AXRole") == "AXRow" else { return false }
        var nodes = [row], i = 0, names = Set<String>()
        while i < nodes.count && Date() < deadline {
            let node = nodes[i]
            i += 1
            guard node.owned(pid) else { continue }
            names.formUnion(finderNamesOn(node))
            nodes += node.children(48 - nodes.count)
        }
        guard names.count == 1, let name = names.first, seen.insert(name).inserted else { return false }
    }
    return seen == finderNames
}

// The offline script is frozen before the turn. WebKit can create the
// options only on expansion. Never choose an option during inspection.
func ticketReady(_ controls: inout [[String: Any]], _ categories: [AXUIElement],
                 _ window: AXUIElement, _ pid: pid_t, _ pin: String) -> Bool {
    problem = "Safari ticket controls unavailable"
    guard categories.count == 1, let category = categories.first,
          category.node("AXWindow").map({ CFEqual($0, window) }) == true,
          category.attr("AXEnabled") as? Bool == true else { return false }

    // Mac::observe puts eligible menu items first in stable order.
    controls = controls.filter { $0["role"] as? String == "AXMenuItem" }
        + controls.filter { $0["role"] as? String != "AXMenuItem" }
    for n in controls.indices { controls[n]["id"] = n + 1 }
    let choices = controls.filter { $0["ticket"] as? String == "billing" }
    let expanded = category.attr("AXExpanded") as? Bool == true
    if let inspection = inspectingPopup, billingChoice == nil {
        problem = "Safari Billing not exposed under pinned category"
        if choices.isEmpty && Date().timeIntervalSince(inspection.opened) < 2 { return false }
        // Dismiss even an unsupported menu when AX can prove its owner.
        checkFront()
        let menu = category.children(16).first { $0.owned(pid) && $0.text("AXRole") == "AXMenu" }
        if let menu, menu.actions.contains("AXCancel") {
            guard AXUIElementPerformAction(menu, "AXCancel" as CFString) == .success
            else { reject("Safari category cancel failed") }
        } else if expanded {
            guard category.press() else { reject("Safari category collapse failed") }
        } else {
            reject("Safari category menu not attached to pinned pop-up")
        }
        guard choices.count == 1 else { reject(problem) }
        billingChoice = choices[0]
        return false
    }

    guard ["summary", "draft"].allSatisfy({ key in controls.contains { $0["ticket"] as? String == key } })
    else { return false }
    problem = "Safari category not in initial state"
    guard !expanded, category.text("AXValue") == "General" else { return false }
    if let billingChoice {
        guard choices.isEmpty else { return false }
        controls.append(billingChoice)
    } else if choices.isEmpty {
        checkFront()
        let action = category.actions.contains("AXPress") ? "AXPress" : "AXShowMenu"
        guard category.actions.contains(action),
              AXUIElementPerformAction(category, action as CFString) == .success
        else { reject("Safari category expansion unavailable") }
        inspectingPopup = (pin, Date())
        return false
    }
    return true
}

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
    if let inspectingPopup, inspectingPopup.pin != pin { reject("ticket window changed during setup") }
    if task == "L3-2" || task == "L3-3" {
        problem = "AXDocument does not identify trial path"
        let path = URL(fileURLWithPath: expected).resolvingSymlinksInPath()
        let document = window.link("AXDocument")
        if task == "L3-2" || !document.isEmpty {
            let url = document.hasPrefix("/") ? URL(fileURLWithPath: document) : URL(string: document)
            guard let url, url.isFileURL, url.resolvingSymlinksInPath().path == path.path else { return nil }
        }
        if task == "L3-3" {
            problem = "Finder trial folder title mismatch"
            guard finderNames.count == 6, window.text("AXTitle") == path.lastPathComponent else { return nil }
            if let switchedPin, pin != switchedPin { reject("Finder window changed during setup") }
        }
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
    var seven: CGRect?, equals: CGRect?
    var web = false, list = false, clear: AXUIElement?
    var pageNodes = Set<Int>(), categories: [AXUIElement] = []
    var pending = 0
    var visibleNames = Set<String>()
    var i = 0
    while i < queue.count && controls.count < 96 && Date() < deadline {
        let e = queue[i]
        i += 1
        guard e.owned(pid) else { continue }
        let role = e.text("AXRole")
        let localPage = role == "AXWebArea" ? e.link("AXURL") == expected : pageNodes.contains(i - 1)
        let start = queue.count
        queue += e.children(512 - queue.count)
        if localPage {
            web = true
            pageNodes.formUnion(start..<queue.count)
        }
        if role.isEmpty || role.contains("Secure") || e.text("AXSubrole") == "AXSecureTextField" { continue }
        if task == "L3-3" {
            if ["AXOutline", "AXTable"].contains(role), matchesFinderList(e, pid) {
                list = true
                break
            }
            if phase == "setup", switchedPin == nil, ["AXImage", "AXGroup", "AXButton", "AXIcon", "AXLayoutItem", "AXCell",
                "AXStaticText", "AXTextField", "AXRow"].contains(role) {
                visibleNames.formUnion(finderNamesOn(e))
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
        let label = e.controlLabel(role)
        if task == "L3-1", role == "AXButton", press {
            switch label.lowercased() {
            case "7": seven = rect
            case "=", "equals", "equal", "イコール", "等号", "計算実行": equals = rect
            case "ac", "c", "clear", "clear all", "all clear", "消去", "すべて消去", "すべてを消去": clear = e
            default: break
            }
        }
        var control: [String: Any] = ["id": controls.count + 1, "role":role, "label":label,
                                     "press": press, "set": set, "enabled": e.enabled(writableMemo: memo && set),
                                     "rect":[rect.minX, rect.minY, rect.width, rect.height]]
        if memo { control["memo"] = true }
        if task == "L3-5", phase == "setup", localPage {
            let key = e.text("AXDOMIdentifier")
            if ["category", "summary", "draft", "send", "billing"].contains(key) {
                control["ticket"] = key
            } else if key.isEmpty {
                switch (role, label) {
                case ("AXPopUpButton", "Category"), ("AXPopUpButton", "General"): control["ticket"] = "category"
                case ("AXTextField", "Summary"): control["ticket"] = "summary"
                case ("AXButton", "Save Draft"): control["ticket"] = "draft"
                case ("AXMenuItem", "Billing"), ("AXButton", "Billing"), ("AXPopUpButton", "Billing"):
                    control["ticket"] = "billing"
                default: break
                }
            }
            if control["ticket"] as? String == "category", role == "AXPopUpButton" { categories.append(e) }
        }
        controls.append(control)
    }
    if task == "L3-5", phase == "setup", web,
       !ticketReady(&controls, categories, window, pid, pin) { return nil }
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
        if phase == "setup" {
            problem = "memo not loaded in a unique pinned AXTextArea"
            guard pending == 1 else { return nil }
            problem = "memo AXTextArea not writable in background"
            guard controls.contains(where: { $0["memo"] as? Bool == true && $0["set"] as? Bool == true
                    && $0["enabled"] as? Bool != false }) else { return nil }
        }
    case "L3-3":
        problem = "Finder list rows do not match seeded files"
        if !list, phase == "setup", switchedPin == nil, visibleNames == finderNames {
            // Only switch the identified folder, never an unrelated main window.
            checkFront()
            guard (app.node("AXMainWindow").map { CFEqual($0, window) } ?? (windows.count == 1))
            else { reject("ambiguous Finder main window") }
            switchedPin = pin
            guard listView(app, pid) else { reject("Finder list view unavailable") }
            return nil
        }
        if !list { return nil }
    case "L3-5", "L3-6":
        problem = "local Safari AXWebArea unavailable"
        if !web { return nil }
    default: break
    }
    checkFront()
    if phase == "close" {
        guard ["L3-2", "L3-3", "L3-5", "L3-6"].contains(task) else { reject("invalid cleanup") }
        guard let button = window.node("AXCloseButton"), button.owned(pid),
              button.press() else { reject("trial window close unavailable") }
        emit(["closed": true])
    }
    return result
}

repeat {
    if let result = snapshot() { emit(result) }
    RunLoop.current.run(until: Date().addingTimeInterval(0.15))
} while Date() < deadline
reject(problem)
