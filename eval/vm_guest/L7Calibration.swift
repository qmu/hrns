import AppKit
import ApplicationServices

// The only input here is one click at the center of the local trial canvas.
// A post is not a receipt. The parent waits for WebKit on the trial port.
func calibrateCanvas(_ element: AXUIElement, _ surface: CGRect, _ pid: pid_t) {
    let point = CGPoint(x: surface.midX, y: surface.midY)
    let system = AXUIElementCreateSystemWide()
    guard canvas, phase == "calibrate", expected.hasSuffix(task == "L7-4" ? "/crop" : "/tiles"),
          AXUIElementSetMessagingTimeout(system, 0.3) == .success,
          let source = CGEventSource(stateID: .hidSystemState),
          let down = CGEvent(mouseEventSource: source, mouseType: .leftMouseDown,
                             mouseCursorPosition: point, mouseButton: .left),
          let up = CGEvent(mouseEventSource: source, mouseType: .leftMouseUp,
                           mouseCursorPosition: point, mouseButton: .left)
    else { reject("canvas calibration unavailable") }
    for event in [down, up] {
        event.flags = []
        event.setIntegerValueField(.mouseEventClickState, value: 1)
        var hit: AXUIElement?
        guard AXUIElementCopyElementAtPosition(system, Float(point.x), Float(point.y), &hit) == .success,
              let hit, hit.owned(pid), CFEqual(hit, element), hit.bounds() == surface,
              NSWorkspace.shared.frontmostApplication?.processIdentifier == pid
        else { reject("canvas calibration hit mismatch") }
        event.timestamp = clock_gettime_nsec_np(CLOCK_UPTIME_RAW)
        event.post(tap: .cghidEventTap)
        if event === down { Thread.sleep(forTimeInterval: 0.060) }
    }
}
