// The Mac window: starts the packed app inside this bundle and shows its page.
import Cocoa
import WebKit

final class Delegate: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate {
    var window: NSWindow!, web: WKWebView!
    let engine = Process(), leash = Pipe()      // the engine stops when this pipe closes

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
            DispatchQueue.main.async { self.web.load(URLRequest(url: url)) }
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

    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ note: Notification) {
        engine.terminationHandler = nil
        try? leash.fileHandleForWriting.close()
    }

    // The page's own dialogs and file button need a hand in a window like this.
    func webView(_ w: WKWebView, runOpenPanelWith p: WKOpenPanelParameters, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping ([URL]?) -> Void) {
        let o = NSOpenPanel()
        o.allowsMultipleSelection = p.allowsMultipleSelection
        o.beginSheetModal(for: window) { done($0 == .OK ? o.urls : nil) }
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) {
        let a = NSAlert()
        a.messageText = m
        a.addButton(withTitle: "OK")
        a.addButton(withTitle: "Cancel")
        a.beginSheetModal(for: window) { done($0 == .alertFirstButtonReturn) }
    }
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler done: @escaping (WKNavigationActionPolicy) -> Void) {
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
        add("View", [("Reload", "reload:", "r")])
        add("Window", [("Minimize", "performMiniaturize:", "m"), ("Close", "performClose:", "w")])
        NSApp.mainMenu = bar
    }
}

let app = NSApplication.shared, delegate = Delegate()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
