import AppKit
import UniformTypeIdentifiers
import WebKit

// The Studio login stays in the user's browser. Only the loopback workspace
// is loaded in the desktop web view.
let app = NSApplication.shared

final class Workspace: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1180, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
    let view: WKWebView = {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        return WKWebView(frame: .zero, configuration: config)
    }()
    let progress = NSProgressIndicator()
    let ports = [5091, 5092, 5093]
    var local: URL?
    var heartbeat: Timer?
    var service: Process?
    var closing = false

    var preferences = NativePreferences.load()
    func tr(_ zh: String, _ en: String) -> String { preferences.text(zh, en) }

    func applyPreferences() {
        app.appearance = preferences.appearance
        let menu = NSMenu()
        func submenu(_ title: String) -> NSMenu {
            let item = menu.addItem(withTitle: title, action: nil, keyEquivalent: "")
            let result = NSMenu(title: title)
            item.submenu = result
            return result
        }
        submenu("Counterframe").addItem(withTitle: tr("結束 Counterframe", "Quit Counterframe"), action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = submenu(tr("編輯", "Edit"))
        for (title, action, key) in [(tr("剪下", "Cut"),"cut:","x"),(tr("複製", "Copy"),"copy:","c"),(tr("貼上", "Paste"),"paste:","v"),(tr("全選", "Select All"),"selectAll:","a")] {
            edit.addItem(withTitle: title, action: Selector(action), keyEquivalent: key)
        }
        let windows = submenu(tr("視窗", "Window"))
        windows.addItem(withTitle: tr("最小化", "Minimize"), action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        app.mainMenu = menu
        app.windowsMenu = windows
        window.title = tr("Counterframe · 直播工作台", "Counterframe · Live workspace")
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        applyPreferences()
        view.configuration.userContentController.add(self, name: "cfInterface")
        view.navigationDelegate = self
        view.uiDelegate = self
        window.setFrameAutosaveName("CounterframeWorkspace")
        window.minSize = NSSize(width: 560, height: 480)
        window.contentView = view
        progress.style = .spinning
        progress.isDisplayedWhenStopped = false
        progress.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(progress)
        NSLayoutConstraint.activate([progress.centerXAnchor.constraint(equalTo: view.centerXAnchor),
                                     progress.centerYAnchor.constraint(equalTo: view.centerYAnchor)])
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        start()
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "cfInterface", message.frameInfo.isMainFrame,
              let url = message.frameInfo.request.url, isLocal(url), url.path == "/desktop",
              let values = message.body as? [String: String],
              let next = NativePreferences(values), next != preferences else { return }
        preferences = next
        applyPreferences()
    }

    func start() {
        heartbeat?.invalidate()
        local = nil
        progress.startAnimation(nil)
        discover { url in
            if let url { self.loadWorkspace(url) }
            else { self.startService() }
        }
    }

    func health(_ base: URL, done: @escaping (Bool) -> Void) {
        let url = base.appendingPathComponent("api/health")
        let request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 1)
        URLSession.shared.dataTask(with: request) { _, response, _ in
            let http = response as? HTTPURLResponse
            let ok = http?.url == url && http?.statusCode == 200
                && http?.value(forHTTPHeaderField: "X-Counterframe") == "local-board"
                && http?.value(forHTTPHeaderField: "X-Counterframe-Desktop") == "3.3"
            DispatchQueue.main.async { if !self.closing { done(ok) } }
        }.resume()
    }

    func discover(_ index: Int = 0, done: @escaping (URL?) -> Void) {
        guard index < ports.count else { return done(nil) }
        let url = URL(string: "http://127.0.0.1:\(ports[index])/")!
        health(url) { ok in
            if ok { done(url) } else { self.discover(index + 1, done: done) }
        }
    }

    func startService() {
        guard let resources = Bundle.main.resourceURL else { return failed(tr("找不到程式資源。請重新解壓縮 Counterframe。", "The application resources are missing. Extract Counterframe again.")) }
        let task = Process()
        task.executableURL = resources.appendingPathComponent("Service/CounterframeService")
        task.arguments = ["--desktop"]
        do { try task.run() } catch { return failed(tr("無法啟動內附服務。請重新解壓縮完整的 App。", "The local service could not start. Extract the complete app again.")) }
        service = task
        waitForService(until: Date().addingTimeInterval(60))
    }

    func waitForService(until deadline: Date) {
        discover { url in
            if let url { return self.loadWorkspace(url) }
            if Date() >= deadline || self.service?.isRunning != true {
                return self.failed(self.tr("工作台無法連線。請確認 5091 至 5093 至少有一個連接埠可供使用，再按重試。", "The workspace could not connect. Free a local port between 5091 and 5093, then choose Retry."))
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) {
                if !self.closing { self.waitForService(until: deadline) }
            }
        }
    }

    func loadWorkspace(_ url: URL) {
        progress.stopAnimation(nil)
        if local != url {
            local = url
            let base = ProcessInfo.processInfo.environment["COUNTERFRAME_DATA_DIR"].map { URL(fileURLWithPath: $0) }
                ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Counterframe")
            let folder = base.appendingPathComponent("studio-desktop-3.3")
            guard let portData = try? Data(contentsOf: folder.appendingPathComponent("port.json")),
                  (try? JSONDecoder().decode(Int.self, from: portData)) == url.port,
                  let key = try? String(contentsOf: folder.appendingPathComponent("control.key"), encoding: .ascii),
                  key.range(of: "^[a-zA-Z0-9_-]{43}$", options: .regularExpression) != nil
            else { return failed(tr("無法驗證桌面工作台。請重新開啟 Counterframe。", "The workspace could not be verified. Reopen Counterframe.")) }
            view.load(URLRequest(url: url.appendingPathComponent("launch").appendingPathComponent(key)))
        }
        heartbeat?.invalidate()
        heartbeat = Timer.scheduledTimer(withTimeInterval: 20, repeats: true) { [weak self] _ in
            self?.health(url) { ok in
                if !ok { self?.start() }
            }
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        window.makeFirstResponder(webView)
    }

    func failed(_ reason: String) {
        progress.stopAnimation(nil)
        let alert = NSAlert()
        alert.messageText = tr("無法開啟工作台", "Could not open the workspace")
        alert.informativeText = reason
        alert.addButton(withTitle: tr("重試", "Retry"))
        alert.addButton(withTitle: tr("結束", "Quit"))
        alert.beginSheetModal(for: window) { reply in
            if reply == .alertFirstButtonReturn { self.start() } else { app.terminate(nil) }
        }
    }

    func isLocal(_ url: URL) -> Bool {
        url.scheme == "http" && url.host == "127.0.0.1" && url.port == local?.port && local != nil
    }

    func external(_ url: URL) {
        guard (isLocal(url) && ["/board", "/board/instagram"].contains(url.path)) || url.scheme == "https" else { return }
        let space = NSWorkspace.shared
        if isLocal(url) || url.host == "studio.youtube.com" {
            for name in ["com.google.Chrome", "com.microsoft.edgemac"] {
                if let browser = space.urlForApplication(withBundleIdentifier: name) {
                    space.open([url], withApplicationAt: browser, configuration: .init(), completionHandler: nil)
                    return
                }
            }
        }
        space.open(url)
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let picker = NSOpenPanel()
        picker.allowedContentTypes = [.png, .jpeg, .webP]
        picker.allowsMultipleSelection = false
        picker.canChooseDirectories = false
        picker.beginSheetModal(for: window) { response in
            completionHandler(response == .OK ? picker.urls : nil)
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if action.targetFrame == nil || !isLocal(url) {
            if action.navigationType == .linkActivated { external(url) }
            return decisionHandler(.cancel)
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if action.navigationType == .linkActivated, let url = action.request.url { external(url) }
        return nil
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ note: Notification) {
        closing = true
        heartbeat?.invalidate()
    }
}

let workspace = Workspace()
app.setActivationPolicy(.regular)
app.delegate = workspace
app.run()
