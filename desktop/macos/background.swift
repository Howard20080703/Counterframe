import AppKit

private let preferences = NativePreferences.load()
private func tr(_ zh: String, _ en: String) -> String { preferences.text(zh, en) }

func notice(_ message: String, _ detail: String, setup: URL? = nil) {
    let app = NSApplication.shared
    app.appearance = preferences.appearance
    app.setActivationPolicy(.accessory)
    app.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = message
    alert.informativeText = detail
    if setup != nil { alert.addButton(withTitle: tr("開啟工作台", "Open workspace")) }
    alert.addButton(withTitle: setup == nil ? tr("好", "OK") : tr("稍後", "Later"))
    if alert.runModal() == .alertFirstButtonReturn, let setup { NSWorkspace.shared.open(setup) }
}

func launch() -> Int32 {
    let app = Bundle.main.bundleURL.resolvingSymlinksInPath().deletingLastPathComponent()
        .appendingPathComponent("Counterframe.app", isDirectory: true)
    guard let main = Bundle(url: app), main.bundleIdentifier == "org.counterframe.desktop",
          let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String,
          main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String == version,
          let root = main.resourceURL else {
        notice(tr("找不到對應版本的 Counterframe", "Matching Counterframe app not found"), tr("請將解壓縮後的兩個 App 放在同一個資料夾，再開啟背景啟動。", "Keep both extracted apps in the same folder, then open the background launcher."))
        return 1
    }
    let service = Process()
    service.executableURL = root.appendingPathComponent("Service/CounterframeService")
    service.arguments = ["--background", "--desktop", "--no-open"]
    let ready = Pipe()
    service.standardOutput = ready
    do { try service.run() } catch {
        notice(tr("無法啟動背景服務", "Could not start the background service"), tr("請重新解壓縮完整程式後再試。", "Extract the complete app and try again."))
        return 1
    }
    try? ready.fileHandleForWriting.close()
    // The service prints its local address once it is ready. Release the launcher immediately.
    if !ready.fileHandleForReading.availableData.isEmpty { return 0 }
    service.waitUntilExit()
    let code = service.terminationStatus
    if code == 3 {
        notice(tr("請先設定 YouTube 頻道", "Set up your YouTube channel first"), tr("請開啟工作台儲存頻道，之後就能直接從背景啟動。", "Save your channel in the workspace to enable background startup."), setup: app)
    } else if code != 0 {
        notice(tr("背景服務無法啟動", "Background startup failed"), tr("請開啟工作台檢查本機連線。", "Open the workspace to check the local connection."), setup: app)
    }
    return code
}

@main
enum BackgroundLauncher {
    static func main() { exit(launch()) }
}
