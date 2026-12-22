import AppKit

// Input is limited to a staged fixture and a single main display.
let cli = CommandLine.arguments
guard cli.count == 3, let pid = pid_t(cli[1]),
      let app = NSRunningApplication(processIdentifier: pid),
      let bundle = app.bundleIdentifier,
      bundle.hasPrefix("org.example.desktopfixture.ladder.") ||
          bundle.hasPrefix("org.example.desktopfixture.reactionfixture.") else { exit(64) }
let action = cli[2]
let raw = FileHandle.standardInput.readDataToEndOfFile()
guard let args = (try? JSONSerialization.jsonObject(with: raw)) as? [String: Any] else { exit(64) }
let display = CGDisplayBounds(CGMainDisplayID())
if action == "size" {
    print(Int(display.width), Int(display.height))
    exit(0)
}
if action == "activate" {
    // A person starts with the app they ask about in front. Without this the
    // canary covers the fixture and every click on it is refused.
    guard let url = app.bundleURL else { exit(77) }
    let options = NSWorkspace.OpenConfiguration()
    options.activates = true
    options.createsNewApplicationInstance = false
    NSWorkspace.shared.openApplication(at: url, configuration: options)
    let end = Date().addingTimeInterval(4)
    while Date() < end {
        RunLoop.current.run(until: Date().addingTimeInterval(0.05))
        if NSWorkspace.shared.frontmostApplication?.processIdentifier == pid { exit(0) }
    }
    exit(77)
}
if action == "screenshot" {
    let temp = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".png")
    func capture() -> Data? {
        defer { try? FileManager.default.removeItem(at: temp) }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        process.arguments = ["-x", "-m", temp.path]
        guard (try? process.run()) != nil else { return nil }
        process.waitUntilExit()
        guard process.terminationStatus == 0, let image = NSImage(contentsOf: temp),
              let width = args["width"] as? Int, let height = args["height"] as? Int,
              let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height,
                                            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0),
              let graphics = NSGraphicsContext(bitmapImageRep: bitmap) else { return nil }
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = graphics
        graphics.imageInterpolation = .high
        image.draw(in: NSRect(x: 0, y: 0, width: width, height: height))
        NSGraphicsContext.restoreGraphicsState()
        return bitmap.representation(using: .jpeg, properties: [.compressionFactor: 0.85])
    }
    guard let bytes = capture() else { exit(74) }
    FileHandle.standardOutput.write(bytes)
    exit(0)
}

if action == "ax_press" && bundle.hasPrefix("org.example.desktopfixture.reactionfixture.") {
    let root = AXUIElementCreateApplication(pid)
    func press(_ node: AXUIElement, _ depth: Int) -> Bool {
        guard depth < 8 else { return false }
        var title: CFTypeRef?
        AXUIElementCopyAttributeValue(node, kAXTitleAttribute as CFString, &title)
        if let title = title as? String, title == args["text"] as? String {
            return AXUIElementPerformAction(node, kAXPressAction as CFString) == .success
        }
        var children: CFTypeRef?
        AXUIElementCopyAttributeValue(node, kAXChildrenAttribute as CFString, &children)
        return ((children as? [AXUIElement]) ?? []).contains { press($0, depth + 1) }
    }
    exit(press(root, 0) ? 0 : 77)
}

func location(_ key: String) -> CGPoint? {
    guard let xy = args[key] as? [Int], xy.count == 2 else { return nil }
    let point = CGPoint(x: xy[0], y: xy[1])
    return display.contains(point) ? point : nil
}

func owned(_ point: CGPoint) -> Bool {
    let windows = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
        as? [[String: Any]] ?? []
    for window in windows {
        guard (window[kCGWindowAlpha as String] as? Double ?? 1) > 0,
              let bounds = window[kCGWindowBounds as String] as? [String: CGFloat],
              let rect = CGRect(dictionaryRepresentation: bounds as CFDictionary),
              rect.contains(point) else { continue }
        return window[kCGWindowOwnerPID as String] as? pid_t == pid
    }
    return false
}

func mouse(_ kind: CGEventType, _ point: CGPoint, count: Int64 = 1) {
    guard let event = CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: point,
                              mouseButton: .left) else { exit(74) }
    event.setIntegerValueField(.mouseEventClickState, value: count)
    event.post(tap: .cghidEventTap)
}

func keyboard(_ code: CGKeyCode, flags: CGEventFlags = [], units: [UInt16] = []) {
    for down in [true, false] {
        guard let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down) else { exit(74) }
        event.flags = flags
        if !units.isEmpty {
            event.keyboardSetUnicodeString(stringLength: units.count, unicodeString: units)
        }
        event.postToPid(pid)
    }
}

guard CGPreflightPostEventAccess() else { exit(77) }
switch action {
case "left_click", "double_click", "mouse_move", "left_click_drag", "scroll":
    guard args["text"] == nil else { exit(64) }
    let at = location("coordinate") ?? (action == "scroll" && args["coordinate"] == nil ? CGEvent(source: nil)?.location : nil)
    guard let at, owned(at) else { exit(77) }
    switch action {
    case "mouse_move":
        mouse(.mouseMoved, at)
    case "left_click_drag":
        guard let start = location("start_coordinate"), owned(start) else { exit(77) }
        mouse(.leftMouseDown, start)
        usleep(30_000)
        mouse(.leftMouseDragged, at)
        mouse(.leftMouseUp, at)
    case "scroll":
        guard let amount = args["scroll_amount"] as? Int32, (1...20).contains(amount),
              let direction = args["scroll_direction"] as? String,
              ["up", "down", "left", "right"].contains(direction),
              let event = CGEvent(scrollWheelEvent2Source: nil, units: .line, wheelCount: 2,
                                  wheel1: direction == "up" ? amount : direction == "down" ? -amount : 0,
                                  wheel2: direction == "left" ? amount : direction == "right" ? -amount : 0,
                                  wheel3: 0) else { exit(64) }
        mouse(.mouseMoved, at)
        event.location = at
        event.post(tap: .cghidEventTap)
    default:
        for count: Int64 in 1...(action == "double_click" ? 2 : 1) {
            mouse(.leftMouseDown, at, count: count)
            mouse(.leftMouseUp, at, count: count)
        }
    }
case "type":
    guard app.isActive, let text = args["text"] as? String, text.utf16.count <= 4096,
          !text.unicodeScalars.contains(where: { CharacterSet.controlCharacters.contains($0) }) else { exit(64) }
    for character in text {
        keyboard(0, units: Array(String(character).utf16))
    }
case "key":
    guard app.isActive, let chord = (args["text"] as? String)?.lowercased() else { exit(64) }
    let repeatCount = args["repeat"] as? Int ?? 1
    guard (1...10).contains(repeatCount) else { exit(64) }
    let keys: [String: CGKeyCode] = ["tab": 48, "return": 36, "enter": 36, "escape": 53,
        "space": 49, "backspace": 51, "page_down": 121, "next": 121, "page_up": 116,
        "prior": 116, "left": 123, "right": 124, "down": 125, "up": 126]
    let parts = chord.split(separator: "+").map(String.init)
    if parts.count == 2, ["cmd", "command", "super", "meta"].contains(parts[0]),
       let code: CGKeyCode = ["a": 0, "f": 3][parts[1]] {
        for _ in 0..<repeatCount { keyboard(code, flags: .maskCommand) }
    } else if let code = keys[chord] {
        for _ in 0..<repeatCount { keyboard(code) }
    } else { exit(64) }
default:
    exit(64)
}
