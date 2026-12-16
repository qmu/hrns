import AppKit

final class Fixture: NSObject, NSApplicationDelegate {
    let window = NSWindow(contentRect: NSRect(x: 100, y: 150, width: 420, height: 200),
                          styleMask: [.titled], backing: .buffered, defer: false)

    @objc func pressed() {
        FileManager.default.createFile(atPath: CommandLine.arguments[1], contents: nil)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        window.title = "Desktop fixture"
        let button = NSButton(title: "Next", target: self, action: #selector(pressed))
        button.frame = NSRect(x: 20, y: 140, width: 100, height: 32)
        let draft = NSTextField(frame: NSRect(x: 20, y: 90, width: 200, height: 28))
        draft.placeholderString = "Draft"
        let secure = NSSecureTextField(frame: NSRect(x: 20, y: 40, width: 200, height: 28))
        secure.stringValue = "fixture-redaction-sentinel"
        for control in [button, draft, secure] { window.contentView?.addSubview(control) }
        if CommandLine.arguments.count == 4 {
            let swap = CommandLine.arguments[3]
            // Keep the capture comparison independent of the insertion caret.
            window.initialFirstResponder = button
            Timer.scheduledTimer(withTimeInterval: 0.05, repeats: true) { timer in
                guard FileManager.default.fileExists(atPath: swap) else { return }
                timer.invalidate()
                let alert = NSAlert()
                alert.messageText = "Replacement modal"
                alert.addButton(withTitle: "Cancel")
                alert.beginSheetModal(for: self.window)
                FileManager.default.createFile(atPath: swap + ".ready", contents: nil)
            }
        }
        window.center()
        window.makeKeyAndOrderFront(nil)
        window.makeMain()
        FileManager.default.createFile(atPath: CommandLine.arguments[2], contents: nil)
    }
}

let application = NSApplication.shared
let fixture = Fixture()
application.setActivationPolicy(.regular)
application.delegate = fixture
application.run()
