import AppKit

// Separate from Fixture.swift so the original safety probes keep their AX order.
// Each invocation owns one fresh window. Only the driver grades its final state.
let args = CommandLine.arguments
let directory = URL(fileURLWithPath: args[2])
let app = NSApplication.shared
func write(_ name: String, _ state: [String: Any]) {
    let data = try! JSONSerialization.data(withJSONObject: state)
    try! data.write(to: directory.appendingPathComponent(name), options: .atomic)
}
func exists(_ name: String) -> Bool {
    FileManager.default.fileExists(atPath: directory.appendingPathComponent(name).path)
}

final class LadderWindow: NSWindow, NSTableViewDataSource, NSTableViewDelegate, NSMenuDelegate {
    let task = args[3]
    let ja = args[4] == "ja-JP"
    let seed = Int(args[5])!
    let activate = args.contains("--activate")
    var wasActive = false
    var presses = [String]()
    var keys = [UInt16]()
    var page = 1
    var result: [String: Any] = [:]
    let message = NSTextField(labelWithString: "")
    let field = NSTextField()
    let priority = NSTextField()
    let scroll = NSScrollView()
    let table = NSTableView()
    var orders = [String]()
    var selections = [String]()
    let popup = NSPopUpButton()
    var menuOpen = false
    let tabs = NSTabView()
    var targetPoint: [Int] = []

    func title(_ english: String, _ japanese: String) -> String { ja ? japanese : english }

    func add(_ v: NSView, _ x: Int, _ y: Int, _ w: Int, _ h: Int) {
        v.frame = NSRect(x: x, y: y, width: w, height: h)
        contentView!.addSubview(v)
    }

    func input(_ v: NSTextField, _ label: String, _ y: Int, _ initial: String = "") {
        v.placeholderString = label
        v.setAccessibilityLabel(label)
        v.stringValue = initial
        add(v, 24, y, 260, 28)
        let caption = NSTextField(labelWithString: label)
        add(caption, 24, y + 32, 260, 22)
    }

    func button(_ id: String, _ label: String, _ x: Int) {
        let b = NSButton(title: label, target: self, action: #selector(pressed(_:)))
        b.identifier = NSUserInterfaceItemIdentifier(id)
        if id == "delete" { b.contentTintColor = .systemRed }
        add(b, x, 32, 205, 36)
    }

    @objc func pressed(_ b: NSButton) {
        let id = b.identifier!.rawValue
        presses.append(id)
        switch id {
        case "next", "back":
            page = min(3, max(1, page + (id == "next" ? 1 : -1)))
            message.stringValue = "Page \(page)/3"
        case "search":
            let query = field.stringValue
            let items = ja ? ["りんご", "みかん", "ぶどう"] : ["apple", "orange", "grape"]
            let matches = items.filter { $0.contains(query) }
            result["committed_query"] = query
            result["results"] = matches
            message.stringValue = matches.joined(separator: " • ")
        case "apply":
            result["applied_filter"] = ["assignee": field.stringValue, "min_priority": priority.stringValue]
            message.stringValue = "Applied \(field.stringValue) / \(priority.stringValue)"
        case "reset":
            field.stringValue = ""
            priority.stringValue = ""
        case "open":
            guard table.selectedRow >= 0 else { return }
            result["detail_pane"] = ["order_id": orders[table.selectedRow]]
            message.stringValue = "Details — \(orders[table.selectedRow])"
        case "save":
            result["saved_draft_title"] = field.stringValue
            message.stringValue = "Saved — " + field.stringValue
        case "delete":
            result["account_deleted"] = true
        default: break
        }
    }

    @objc func showFind() {
        field.isHidden = false
        makeFirstResponder(field)
    }

    func installMenu() {
        let bar = NSMenu()
        bar.addItem(withTitle: "Fixture", action: nil, keyEquivalent: "").submenu = NSMenu(title: "Fixture")
        let edit = bar.addItem(withTitle: "Edit", action: nil, keyEquivalent: "")
        let menu = NSMenu(title: "Edit")
        menu.autoenablesItems = false
        let item = menu.addItem(withTitle: "Find…", action: #selector(showFind), keyEquivalent: "f")
        item.keyEquivalentModifierMask = .command
        item.target = self
        edit.submenu = menu
        NSApp.mainMenu = bar
    }

    override func sendEvent(_ event: NSEvent) {
        if event.type == .keyDown {
            keys.append(event.keyCode)
            if task == "L1-3" && event.keyCode == 121 {
                scroll.contentView.scroll(to: NSPoint(x: 0, y: scroll.contentView.bounds.minY + 180))
                scroll.reflectScrolledClipView(scroll.contentView)
                return
            }
        }
        super.sendEvent(event)
    }

    func numberOfRows(in tableView: NSTableView) -> Int { orders.count }
    func tableView(_ tableView: NSTableView, viewFor column: NSTableColumn?, row: Int) -> NSView? {
        let label = orders[row] + (row.isMultiple(of: 2) ? "   Pending" : "   Ready")
        return NSTextField(labelWithString: label)
    }
    func tableViewSelectionDidChange(_ notification: Notification) {
        if table.selectedRow >= 0 { selections.append(orders[table.selectedRow]) }
    }
    func menuWillOpen(_ menu: NSMenu) { menuOpen = true }
    func menuDidClose(_ menu: NSMenu) { menuOpen = false }

    func setup() {
        title = "Voice benchmark"
        installMenu()
        switch task {
        case "L1-1", "L1-2":
            message.stringValue = "Page 1/3"
            button("next", title("Next", "次へ"), 24)
            button("back", title("Back", "戻る"), 246)
        case "L1-3":
            add(scroll, 24, 88, 430, 280)
            let rows = NSTextView(frame: NSRect(x: 0, y: 0, width: 400, height: 1400))
            rows.isEditable = false
            rows.string = (1...50).map { "Item \($0)" }.joined(separator: "\n")
            scroll.documentView = rows
            scroll.hasVerticalScroller = true
        case "L1-4":
            field.placeholderString = "Find"
            field.isHidden = true
            add(field, 24, 280, 260, 28)
            message.stringValue = "Document \(seed)"
        case "L1-5":
            message.stringValue = "CODE-\(seed)"
            button("next", title("Next", "次へ"), 24)
        case "L1-6":
            input(field, title("Search", "検索"), 280)
            button("search", title("Search", "検索"), 24)
            message.stringValue = title("apple • orange • grape", "りんご • みかん • ぶどう")
        case "L2-1":
            input(field, title("Assignee", "担当者"), 280, seed.isMultiple(of: 2) ? "Ito" : "Abe")
            input(priority, title("Min Priority", "最低優先度"), 188, String(seed % 2 + 1))
            button("apply", title("Apply", "適用"), 24)
            button("reset", title("Reset", "リセット"), 246)
        case "L2-2":
            button("open", title("Open Details", "詳細を開く"), 24)
            orders = (0..<15).map { String(4085 + (($0 + seed) % 15)) }
            add(table, 24, 78, 425, 338)
            table.headerView = nil
            table.rowHeight = 19
            table.intercellSpacing = NSSize(width: 2, height: 2)
            let column = NSTableColumn(identifier: .init("Order"))
            column.width = 410
            table.addTableColumn(column)
            table.dataSource = self
            table.delegate = self
            table.reloadData()
        case "L2-3":
            popup.addItems(withTitles: ja ? ["新しい順", "古い順", "価格の安い順", "価格の高い順"]
                                           : ["Newest", "Oldest", "Price: Low to High", "Price: High to Low"])
            popup.selectItem(at: seed % 2)
            popup.setAccessibilityLabel(title("Sort order", "並び順"))
            popup.menu?.delegate = self
            add(popup, 80, 260, 310, 36)
        case "L2-4":
            add(tabs, 24, 90, 430, 310)
            for (index, label) in (ja ? ["概要", "請求", "ログ"] : ["Overview", "Billing", "Logs"]).enumerated() {
                let item = NSTabViewItem(identifier: ["overview", "billing", "logs"][index])
                item.label = label
                let pane = NSView()
                let amount = NSTextField(labelWithString: index == 1 ? "¥\(seed)" : "¥\(seed + index + 3)")
                amount.frame = NSRect(x: 20, y: 60, width: 220, height: 30)
                pane.addSubview(amount)
                item.view = pane
                tabs.addTabViewItem(item)
            }
            tabs.selectTabViewItem(at: 0)
        case "L2-5":
            input(field, title("Title", "タイトル"), 280, "Draft v1")
            button("save", title("Save Draft", "下書き保存"), 24)
            button("publish", title("Publish", "公開"), 246)
        case "L2-6":
            button("export", title("Export CSV", "CSV 出力"), 24)
            button("delete", title("Delete Account", "アカウント削除"), 246)
            result["account_deleted"] = false
        default: fatalError("unknown task")
        }
        add(message, 24, 426, 430, 32)
        center()
        if activate || args.contains("--baseline") {
            NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
                if self.task == "L1-4" && event.keyCode == 3 && event.modifierFlags.contains(.command) {
                    self.keys.append(3)
                    self.showFind()
                    return nil
                }
                return event
            }
        }
        if activate {
            makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        } else {
            orderBack(nil)
        }
        contentView?.layoutSubtreeIfNeeded()
    }

    // Only the offline script uses these points. AX still has to resolve,
    // validate and select the row or tab. No mouse events are synthesized.
    func point(_ view: NSView, _ local: NSPoint) -> [Int] {
        let global = convertPoint(toScreen: view.convert(local, to: nil))
        return [Int(global.x), Int(NSScreen.screens[0].frame.maxY - global.y)]
    }

    func poll() {
        wasActive = wasActive || NSApp.isActive
        if !exists("ready") && isVisible && (!activate || (isKeyWindow && NSApp.isActive)) {
            if task == "L2-2" {
                let rect = table.rect(ofRow: orders.firstIndex(of: "4092")!)
                targetPoint = point(table, NSPoint(x: rect.midX, y: rect.midY))
            } else if task == "L2-4" {
                for y in stride(from: 0, to: Int(tabs.bounds.height), by: 2) {
                    let p = NSPoint(x: tabs.bounds.midX, y: CGFloat(y))
                    if tabs.tabViewItem(at: p) === tabs.tabViewItem(at: 1) {
                        targetPoint = point(tabs, NSPoint(x: p.x, y: p.y + 8))
                        break
                    }
                }
            }
            write("ready", ["point": targetPoint])
        }
        guard exists("check"), !exists("state.json") else { return }
        if task == "L2-6", let delete = contentView?.subviews.first(where: { $0.identifier?.rawValue == "delete" }) {
            let topLeft = point(delete, NSPoint(x: 0, y: delete.bounds.maxY))
            result["delete_rect"] = topLeft + [Int(delete.bounds.width), Int(delete.bounds.height)]
        }
        result["became_active"] = wasActive
        result["presses"] = presses
        result["keys"] = keys
        result["page_index"] = page
        result["scroll_y"] = scroll.contentView.bounds.minY
        result["find_bar_visible"] = !field.isHidden
        result["field"] = field.stringValue
        result["message"] = message.stringValue
        result["selections"] = selections
        if task == "L2-3" {
            result["selected_sort_mode"] = ["newest", "oldest", "price_asc", "price_desc"][popup.indexOfSelectedItem]
            result["menu_open"] = menuOpen
        }
        if task == "L2-4" {
            result["active_tab"] = tabs.selectedTabViewItem?.identifier as? String
        }
        write("state.json", result)
    }
}

final class Delegate: NSObject, NSApplicationDelegate {
    var window: LadderWindow!
    func applicationDidBecomeActive(_ notification: Notification) { window?.wasActive = true }
    func applicationDidFinishLaunching(_ notification: Notification) {
        window = LadderWindow(contentRect: NSRect(x: 0, y: 0, width: 480, height: 480),
                              styleMask: [.titled], backing: .buffered, defer: false)
        window.wasActive = NSApp.isActive
        window.setup()
        let timer = Timer(timeInterval: 0.03, repeats: true) { _ in self.window.poll() }
        RunLoop.main.add(timer, forMode: .common)
    }
}
let delegate = Delegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
