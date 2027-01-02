// The Mac window: starts the packed app inside this bundle and shows its page.
import Carbon.HIToolbox
import Cocoa
import WebKit

final class Delegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!, web: WKWebView!
    let engine = Process(), leash = Pipe()      // the engine stops when this pipe closes
    let overlay = Overlay()

    func applicationDidFinishLaunching(_ note: Notification) {
        menu()
        web = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        web.uiDelegate = self
        web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1180, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "PokeMMO Breeder"
        window.contentMinSize = NSSize(width: 380, height: 480)
        window.contentView = web
        window.isReleasedWhenClosed = false
        window.center()
        window.setFrameAutosaveName("main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        start()
    }

    func start() {
        let out = Pipe()
        engine.executableURL = Bundle.main.resourceURL!.appendingPathComponent("engine/breeder")
        engine.arguments = ["--window"]
        engine.standardInput = leash
        engine.standardOutput = out
        engine.terminationHandler = { _ in DispatchQueue.main.async { self.fail("It stopped unexpectedly. Open it again to carry on. Your list is saved.") } }
        var seen = ""
        out.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            if d.isEmpty { h.readabilityHandler = nil; return }
            seen += String(decoding: d, as: UTF8.self)
            guard let end = seen.firstIndex(of: "\n"), let url = URL(string: String(seen[..<end])) else { return }
            h.readabilityHandler = nil
            DispatchQueue.main.async { self.web.load(URLRequest(url: url)); self.overlay.start(url, self) }
        }
        do { try engine.run() } catch { fail(error.localizedDescription) }
    }

    func fail(_ why: String) {
        let a = NSAlert()
        a.messageText = "PokeMMO Breeder can't continue"
        a.informativeText = why
        a.runModal()
        NSApp.terminate(nil)
    }

    // Closing the window while the game is open keeps the button in the game working. Without the game it quits.
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { !(overlay.on && Overlay.game() != nil) }
    func applicationShouldHandleReopen(_ app: NSApplication, hasVisibleWindows: Bool) -> Bool { window.makeKeyAndOrderFront(nil); return true }
    @objc func toggleOverlay(_ item: NSMenuItem) { overlay.on.toggle(); item.state = overlay.on ? .on : .off }
    func applicationWillTerminate(_ note: Notification) {
        engine.terminationHandler = nil
        try? leash.fileHandleForWriting.close()
    }

    // The page's own dialogs and file button need a hand in a window like this.
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping ([URL]?) -> Void) {
        let o = NSOpenPanel()
        o.allowsMultipleSelection = p.allowsMultipleSelection
        o.beginSheetModal(for: w.window ?? window) { done($0 == .OK ? o.urls : nil) }
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) {
        let a = NSAlert()
        a.messageText = m
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: "Cancel")
        a.beginSheetModal(for: w.window ?? window) { done($0 == .alertFirstButtonReturn) }
    }
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler done: @escaping (WKNavigationActionPolicy) -> Void) {
        if a.request.url?.scheme == "breeder-quit" { done(.cancel); return NSApp.terminate(nil) }       // the new version is ready to go in (app/update.py)
        guard let u = a.request.url, let host = u.host, host != "127.0.0.1" else { return done(.allow) }
        NSWorkspace.shared.open(u)          // links to other sites open in the normal browser
        done(.cancel)
    }

    func menu() {
        let bar = NSMenu()
        func add(_ title: String, _ items: [(String, String, String)]) {
            let m = NSMenu(title: title), holder = NSMenuItem()
            for (name, action, key) in items { m.addItem(withTitle: name, action: Selector((action)), keyEquivalent: key) }
            holder.submenu = m
            bar.addItem(holder)
        }
        add("PokeMMO Breeder", [("About PokeMMO Breeder", "orderFrontStandardAboutPanel:", ""), ("Hide", "hide:", "h"), ("Quit PokeMMO Breeder", "terminate:", "q")])
        add("Edit", [("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")])
        add("View", [("Reload", "reload:", "r"), ("Show Button Over PokeMMO", "toggleOverlay:", "")])
        bar.items.last?.submenu?.items.last?.state = overlay.on ? .on : .off
        add("Window", [("Minimize", "performMiniaturize:", "m"), ("Close", "performClose:", "w")])
        NSApp.mainMenu = bar
    }
}

/// A round button on top of the game, and the panel it opens. These are this app's own windows: nothing goes into the game,
/// is read from it, or is clicked or typed in it. All it asks the system is which app is in front and where its window is.
final class Overlay: NSObject {
    private var button: FloatingPanel!, panel: FloatingPanel!, web: WKWebView!, hotKey: EventHotKeyRef?
    private let store = UserDefaults.standard
    var on: Bool {
        get { store.object(forKey: "overlay") as? Bool ?? true }
        set { store.set(newValue, forKey: "overlay"); refresh() }
    }

    static func isGame(_ a: NSRunningApplication?) -> Bool {
        guard let a, a.bundleIdentifier != Bundle.main.bundleIdentifier else { return false }
        return a.localizedName == "PokeMMO" || a.executableURL?.lastPathComponent == "PokeMMO"
    }
    static func game() -> NSRunningApplication? { NSWorkspace.shared.runningApplications.first(where: isGame) }

    func start(_ url: URL, _ owner: WKUIDelegate & WKNavigationDelegate) {
        button = FloatingPanel(contentRect: NSRect(x: 0, y: 0, width: 52, height: 52), styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        button.isOpaque = false
        button.backgroundColor = .clear
        let face = RoundButton(frame: NSRect(x: 0, y: 0, width: 52, height: 52))
        face.pressed = { [weak self] in self?.toggle() }
        face.moved = { [weak self] in self?.remember() }
        button.contentView = face

        web = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
        web.uiDelegate = owner
        web.navigationDelegate = owner
        panel = FloatingPanel(contentRect: NSRect(x: 0, y: 0, width: 620, height: 820),
                              styleMask: [.titled, .closable, .resizable, .utilityWindow, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.title = "PokeMMO Breeder"
        panel.contentMinSize = NSSize(width: 360, height: 360)
        panel.contentView = web
        panel.setFrameAutosaveName("overlay-panel")
        web.load(URLRequest(url: URL(string: "/?panel", relativeTo: url)!))

        for name in [NSWorkspace.didActivateApplicationNotification, NSWorkspace.didTerminateApplicationNotification, NSWorkspace.activeSpaceDidChangeNotification] {
            NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(refresh), name: name, object: nil)
        }
        shortcut()
        refresh()
    }

    /// Only there while the game is the app in front.
    @objc func refresh() {
        guard button != nil else { return }
        let front = NSWorkspace.shared.frontmostApplication
        guard on, Overlay.isGame(front) else {
            button.orderOut(nil)
            if panel.isVisible { panel.orderOut(nil); wasOpen = true }
            return
        }
        if !button.isVisible { place(front!) ; button.orderFrontRegardless() }
        if wasOpen { wasOpen = false; panel.orderFrontRegardless() }
    }
    private var wasOpen = false

    @objc func toggle() {
        guard on, Overlay.isGame(NSWorkspace.shared.frontmostApplication) else { return }
        if panel.isVisible { return panel.orderOut(nil) }
        if !store.bool(forKey: "overlay-placed") {          // the first time, right under the button; after that, where the player left it
            store.set(true, forKey: "overlay-placed")
            let b = button.frame, low = button.screen?.visibleFrame.minY ?? 0
            let size = NSSize(width: 620, height: max(480, min(850, b.minY - 8 - low - 12)))
            panel.setFrame(NSRect(x: b.maxX - size.width, y: b.minY - 8 - size.height, width: size.width, height: size.height), display: false)
        }
        panel.setFrame(panel.constrainFrameRect(panel.frame, to: button.screen), display: false)
        panel.makeKeyAndOrderFront(nil)
    }

    /// Where the player left it, or the top right corner of the game's window.
    private func place(_ game: NSRunningApplication) {
        var spot: NSPoint?
        if let s = store.string(forKey: "overlay-button") { spot = NSPointFromString(s) }
        if let s = spot, !NSScreen.screens.contains(where: { $0.visibleFrame.insetBy(dx: -10, dy: -10).contains(s) }) { spot = nil }
        if spot == nil, let top = NSScreen.screens.first?.frame.maxY {
            let all = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
            let rects = all.filter { $0[kCGWindowOwnerPID as String] as? pid_t == game.processIdentifier }
                .compactMap { ($0[kCGWindowBounds as String] as? NSDictionary).flatMap { CGRect(dictionaryRepresentation: $0) } }
            if let r = rects.max(by: { $0.width * $0.height < $1.width * $1.height }) { spot = NSPoint(x: r.maxX - 68, y: top - r.minY - 108) }
        }
        let screen = NSScreen.main?.visibleFrame ?? .zero
        button.setFrameOrigin(spot ?? NSPoint(x: screen.maxX - 68, y: screen.maxY - 108))
    }
    private func remember() { store.set(NSStringFromPoint(button.frame.origin), forKey: "overlay-button") }

    /// Control + Option + B does the same as the button. The system only tells this app about that one combination.
    private func shortcut() {
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, _, me in
            Unmanaged<Overlay>.fromOpaque(me!).takeUnretainedValue().toggle()
            return noErr
        }, 1, &kind, Unmanaged.passUnretained(self).toOpaque(), nil)
        RegisterEventHotKey(UInt32(kVK_ANSI_B), UInt32(controlKey | optionKey), EventHotKeyID(signature: 0x42524544, id: 1), GetApplicationEventTarget(), 0, &hotKey)
    }
}

/// Stays above the game, also in full screen, and can be typed in without the game losing its place in front.
final class FloatingPanel: NSPanel {
    override init(contentRect: NSRect, styleMask: NSWindow.StyleMask, backing: NSWindow.BackingStoreType, defer flag: Bool) {
        super.init(contentRect: contentRect, styleMask: styleMask, backing: backing, defer: flag)
        level = .floating
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        hidesOnDeactivate = false
        isReleasedWhenClosed = false
        isFloatingPanel = true
    }
    override var canBecomeKey: Bool { styleMask.contains(.titled) }
    // This app's menu isn't the one on screen then, so the usual shortcuts are passed on here.
    override func performKeyEquivalent(with e: NSEvent) -> Bool {
        if super.performKeyEquivalent(with: e) { return true }
        guard e.modifierFlags.intersection(.deviceIndependentFlagsMask) == .command, let k = e.charactersIgnoringModifiers,
              let action = ["c": "copy:", "v": "paste:", "x": "cut:", "a": "selectAll:", "w": "performClose:"][k] else { return false }
        return NSApp.sendAction(Selector((action)), to: k == "w" ? self : nil, from: self)
    }
}

/// The app's icon in a circle. Click to open, drag to move.
final class RoundButton: NSView {
    var pressed: (() -> Void)?, moved: (() -> Void)?
    private var from: NSPoint?, start = NSPoint.zero, dragged = false
    override init(frame: NSRect) {
        super.init(frame: frame)
        toolTip = "PokeMMO Breeder (Control + Option + B). Drag to move."
        setAccessibilityElement(true)
        setAccessibilityRole(.button)
        setAccessibilityLabel("PokeMMO Breeder")
    }
    required init?(coder: NSCoder) { fatalError() }
    override func accessibilityPerformPress() -> Bool { pressed?(); return true }
    override func acceptsFirstMouse(for e: NSEvent?) -> Bool { true }
    override func draw(_ r: NSRect) { NSApp.applicationIconImage.draw(in: bounds.insetBy(dx: 2, dy: 2)) }
    override func mouseDown(with e: NSEvent) { from = NSEvent.mouseLocation; start = window!.frame.origin; dragged = false }
    override func mouseDragged(with e: NSEvent) {
        guard let from else { return }
        let now = NSEvent.mouseLocation, x = now.x - from.x, y = now.y - from.y
        if dragged || abs(x) + abs(y) > 4 { dragged = true; window!.setFrameOrigin(NSPoint(x: start.x + x, y: start.y + y)) }
    }
    override func mouseUp(with e: NSEvent) { dragged ? moved?() : pressed?(); from = nil }
}

let app = NSApplication.shared, delegate = Delegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
