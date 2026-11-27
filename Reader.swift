import AppKit
import ApplicationServices
import CoreText
import Foundation

func isCounterPage(_ url: URL?, channel: String) -> Bool {
    guard let url, let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
          parts.scheme == "https", parts.host?.lowercased() == "studio.youtube.com",
          parts.user == nil, parts.password == nil, parts.port == nil else { return false }
    let base = "/channel/\(channel)/analytics/"
    let paths = [base + "hub_overview/explore", base + "tab-overview/period-default/explore"]
    guard paths.contains(parts.path) else { return false }
    let query = parts.queryItems ?? []
    return [("entity_type", "CHANNEL"), ("entity_id", channel), ("explore_type", "SUBSCRIBERS")].allSatisfy { key, value in
        query.filter { $0.name == key }.map(\.value) == [value]
    }
}

func countFromText(_ glyphs: [String]) -> String? {
    var parts = glyphs.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
    if let label = parts.last?.lowercased(),
       ["subscribers", "subscriber", "訂閱人數", "订阅人数", "訂閱人數目", "订阅者人数"].contains(label) {
        parts.removeLast()
    }
    guard !parts.isEmpty, parts.count <= 19,
          parts.count == 1 || parts.allSatisfy({ $0.utf8.count == 1 }) else { return nil }
    let text = parts.joined()
    guard text.range(of: #"\A(?:0|[1-9][0-9]{0,14}|[1-9][0-9]{0,2}(?:,[0-9]{3}){1,4})\z"#,
                     options: .regularExpression) != nil else { return nil }
    return text.replacingOccurrences(of: ",", with: "")
}

func attribute(_ element: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    guard AXUIElementCopyAttributeValue(element, key as CFString, &result) == .success else { return nil }
    return result
}

func documentURL(_ element: AXUIElement, _ name: String) -> URL? {
    let value = attribute(element, name)
    if let url = value as? URL { return url }
    return (value as? String).flatMap(URL.init(string:))
}

// Skip an entire branch when an AX request is incomplete instead of joining partial digits.
func children(_ element: AXUIElement, _ key: String = "AXChildren", limit: Int = 128) -> [AXUIElement]? {
    var result: CFArray?
    let status = AXUIElementCopyAttributeValues(element, key as CFString, 0, limit + 1, &result)
    if status == .noValue || status == .attributeUnsupported { return [] }
    guard status == .success, let nodes = result as? [AXUIElement], nodes.count <= limit else { return nil }
    return nodes
}

func role(_ element: AXUIElement) -> String { attribute(element, "AXRole") as? String ?? "" }

// Only native container structure and the URL of each top-level web area are inspected
// before confirming the selected tab. Never traverse other documents, toolbars or inputs.
func document(in window: AXUIElement, channel: String) -> AXUIElement? {
    if let url = documentURL(window, "AXDocument"), !isCounterPage(url, channel: channel) { return nil }
    var stack = [window], visited = 0
    while let node = stack.popLast(), visited < 128 {
        visited += 1
        switch role(node) {
        case "AXWebArea":
            if isCounterPage(documentURL(node, "AXURL"), channel: channel) { return node }
        case "AXWindow", "AXGroup", "AXSplitGroup", "AXScrollArea", "AXTabGroup", "AXLayoutArea", "AXUnknown":
            if let next = children(node) { stack.append(contentsOf: next.reversed()) }
        default: break
        }
    }
    return nil
}

func counterArea(in doc: AXUIElement) -> AXUIElement? {
    var stack = children(doc) ?? [], visited = 0
    let deadline = ProcessInfo.processInfo.systemUptime + 2.5
    while let node = stack.popLast(), visited < 800, ProcessInfo.processInfo.systemUptime < deadline {
        visited += 1
        let id = attribute(node, "AXDOMIdentifier") as? String
        if id == "counter-area" { return node }
        if id == "counter", let classes = attribute(node, "AXDOMClassList") as? [String],
           classes.contains("yta-explore-subscribers") { return node }
        // A new iframe, input, chart or menu cannot contain the Studio overlay.
        switch role(node) {
        case "AXGroup", "AXScrollArea", "AXDialog", "AXSheet", "AXSplitGroup", "AXLayoutArea", "AXUnknown":
            if let next = children(node) { stack.append(contentsOf: next.reversed()) }
        default: break
        }
    }
    return nil
}

func areaCount(_ area: AXUIElement) -> String? {
    var stack = [area], text: [String] = [], visited = 0
    // The digit container and the localized caption are siblings in Studio.
    if let direct = children(area), direct.count == 2, role(direct[0]) == "AXGroup",
       role(direct[1]) == "AXStaticText" { stack = [direct[0]] }
    while let node = stack.popLast() {
        visited += 1
        guard visited <= 100 else { return nil }
        switch role(node) {
        case "AXStaticText":
            guard let value = attribute(node, "AXValue") as? String else { return nil }
            text.append(value)
        case "AXGroup", "AXLayoutArea", "AXUnknown":
            guard let next = children(node), !next.isEmpty else { return nil }
            // When Chromium exposes the animation slots, accept one glyph per slot.
            if let classes = attribute(node, "AXDOMClassList") as? [String],
               classes.contains("counter-symbol"), next.count != 1 { return nil }
            stack.append(contentsOf: next.reversed())
        default: return nil
        }
    }
    return countFromText(text)
}

struct Sample: Equatable {
    let status: String
    var count: String? = nil
}

final class StudioReader {
    let channel: String
    private var cachedDocument: AXUIElement?
    private var cachedArea: AXUIElement?
    private var candidate: String?
    private var enhancedApp: AXUIElement?
    private var matchedPID: pid_t?

    private let browsers = ["com.google.Chrome", "com.microsoft.edgemac"]

    func releaseBrowser() {
        if let app = enhancedApp {
            _ = AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface" as CFString, kCFBooleanFalse)
        }
        enhancedApp = nil
        cachedDocument = nil
        cachedArea = nil
    }

    private func enableTree(in app: AXUIElement) {
        if let previous = enhancedApp {
            if CFEqual(app, previous) { return }
            releaseBrowser()
        }
        if attribute(app, "AXEnhancedUserInterface") as? Bool == true { return }
        if AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue) == .success {
            enhancedApp = app
        }
    }

    init(channel: String) { self.channel = channel }

    // Called only by the explicit restore button. Never activate a browser to discover its URL.
    func showStudio() -> Int32 {
        guard AXIsProcessTrusted() else { return 4 }
        var result: Int32 = 3
        func selected(_ window: AXUIElement) -> Bool? {
            if let url = documentURL(window, "AXDocument"), url.scheme != nil {
                return isCounterPage(url, channel: channel)
            }
            return document(in: window, channel: channel) == nil ? nil : true
        }
        for process in browsers.flatMap({ NSRunningApplication.runningApplications(withBundleIdentifier: $0) }) {
            let app = AXUIElementCreateApplication(process.processIdentifier)
            guard let windows = attribute(app, "AXWindows") as? [AXUIElement], windows.count <= 100 else {
                result = 4
                continue
            }
            for window in windows {
                guard let matches = selected(window) else { result = 4; continue }
                guard matches else { continue }
                guard selected(window) == true else { result = 4; continue }
                _ = AXUIElementSetAttributeValue(window, "AXMinimized" as CFString, kCFBooleanFalse)
                _ = AXUIElementSetAttributeValue(window, "AXMain" as CFString, kCFBooleanTrue)
                _ = AXUIElementPerformAction(window, kAXRaiseAction as CFString)
                if let main = attribute(app, "AXMainWindow"), CFEqual(main, window), selected(window) == true {
                    _ = process.activate(options: [])
                }
                return 0
            }
        }
        return result
    }

    private func count(in doc: AXUIElement) -> String? {
        let sameDocument = cachedDocument.map { CFEqual($0, doc) } ?? false
        if sameDocument, let cachedArea, let count = areaCount(cachedArea) { return count }
        if !sameDocument { candidate = nil }
        cachedDocument = doc
        cachedArea = counterArea(in: doc)
        return cachedArea.flatMap(areaCount)
    }

    private func sampleDocument() -> Sample {
        var apps = browsers.flatMap { NSRunningApplication.runningApplications(withBundleIdentifier: $0) }
        if let index = apps.firstIndex(where: { $0.processIdentifier == matchedPID }) {
            apps.swapAt(0, index)
        }
        var background = false
        for process in apps {
            let app = AXUIElementCreateApplication(process.processIdentifier)
            _ = role(app)
            for window in (children(app, "AXWindows", limit: 100) ?? []) {
                let url = documentURL(window, "AXDocument")
                let target = isCounterPage(url, channel: channel)
                if process.isHidden || attribute(window, "AXMinimized") as? Bool == true {
                    if target { background = true }
                    continue
                }
                if url != nil && !target { continue }
                // Chromium exposes the selected tab's URL on its native window, including in Edge.
                // Retain the single-browser fallback for versions that omit that attribute.
                if target || apps.count == 1 { enableTree(in: app) }
                guard let doc = document(in: window, channel: channel) else { continue }
                matchedPID = process.processIdentifier
                guard let count = count(in: doc),
                      !process.isHidden, attribute(window, "AXMinimized") as? Bool != true,
                      let selected = document(in: window, channel: channel), CFEqual(selected, doc) else {
                    return Sample(status: "unstable")
                }
                return Sample(status: "live", count: count)
            }
        }
        cachedArea = nil
        cachedDocument = nil
        return Sample(status: background ? "background" : "waiting")
    }

    func sample() -> Sample {
        guard AXIsProcessTrusted() else {
            candidate = nil
            return Sample(status: "permission")
        }
        let next = sampleDocument()
        defer { candidate = next.count }
        if next.count != nil && next.count != candidate {
            return Sample(status: "unstable")
        }
        return next
    }
}

func output(_ object: Any) {
    guard var data = try? JSONSerialization.data(withJSONObject: object) else { exit(1) }
    data.append(10)
    FileHandle.standardOutput.write(data)
}

// Resolve each installed face individually: a family's bold and regular faces can
// have different names and glyph coverage. Core Text never falls back in this glyph API.
func fontRecords() -> [[String: Any]] {
    let manager = NSFontManager.shared
    let probe = Array("0123456789訂閱人數".utf16)
    var rows = [[String: Any]]()
    for family in manager.availableFontFamilies where !family.hasPrefix(".") {
        for member in manager.availableMembers(ofFontFamily: family) ?? [] {
            guard let name = member.first as? String, let font = NSFont(name: name, size: 24) else { continue }
            let ct = font as CTFont
            let traits = CTFontCopyTraits(ct) as NSDictionary
            let value = (traits[kCTFontWeightTrait] as? NSNumber)?.doubleValue ?? 0
            let weights = [-0.8, -0.6, -0.4, 0, 0.23, 0.3, 0.4, 0.56, 0.62]
            let nearest = weights.indices.min { abs(weights[$0] - value) < abs(weights[$1] - value) } ?? 3
            var glyphs = [CGGlyph](repeating: 0, count: probe.count)
            _ = CTFontGetGlyphsForCharacters(ct, probe, &glyphs, probe.count)
            var row: [String: Any] = [
                "family": family, "full": CTFontCopyFullName(ct), "postscript": CTFontCopyPostScriptName(ct),
                "weight": (nearest + 1) * 100, "italic": CTFontGetSymbolicTraits(ct).contains(.traitItalic),
                "digits": !glyphs[..<10].contains(0), "chinese": !glyphs[10...].contains(0)
            ]
            // OS/2 gives the actual CSS weight class for static faces. Core Text
            // also exposes the selected coordinates of named variable instances.
            if let table = CTFontCopyTable(ct, 0x4f532f32, []) as Data?, table.count >= 6 {
                let weight = Int(table[4]) * 256 + Int(table[5])
                if (1...1000).contains(weight) { row["weight"] = weight }
            }
            row["styleName"] = member.dropFirst().first as? String
            if let fvar = CTFontCopyTable(ct, 0x66766172, []) as Data?, fvar.count <= 256_000 {
                row["fvarTable"] = fvar.base64EncodedString()
                row["traitWeight"] = (nearest + 1) * 100
                if let values = CTFontCopyVariation(ct) as? [NSNumber: NSNumber] {
                    row["coordinates"] = Dictionary(uniqueKeysWithValues: values.map { ($0.key.stringValue, $0.value) })
                }
            }
            if let table = CTFontCopyTable(ct, 0x6e616d65, []) as Data?, table.count <= 2_000_000 {
                row["nameTable"] = table.base64EncodedString()
            }
            if let url = CTFontCopyAttribute(ct, kCTFontURLAttribute) as? URL, url.isFileURL {
                row["_path"] = url.path
            }
            rows.append(row)
        }
    }
    return rows
}

// Inspect only the executable and command arguments of the marked login PID.
// A recycled PID, headless reader, or daily browser must never receive Quit.
func closeGoogleLogin(_ pid: pid_t, profile: URL) -> Bool {
    guard profile.lastPathComponent == "browser-profile",
          let instance = NSRunningApplication(processIdentifier: pid), let started = instance.launchDate,
          let executable = instance.executableURL?.path,
          ["com.google.Chrome", "com.microsoft.edgemac"].contains(instance.bundleIdentifier ?? "") else { return false }
    let task = Process(), output = Pipe()
    task.executableURL = URL(fileURLWithPath: "/bin/ps")
    task.arguments = ["-ww", "-p", String(pid), "-o", "command="]
    task.standardOutput = output
    task.standardError = FileHandle.nullDevice
    do { try task.run() } catch { return false }
    let data = output.fileHandleForReading.readDataToEndOfFile()
    task.waitUntilExit()
    let command = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    let prefix = executable + " --user-data-dir=" + profile.path + " --no-first-run --no-default-browser-check --disable-background-mode "
    let endings = ["--app=https://accounts.google.com/",
                   "--new-window https://accounts.google.com/AccountChooser?continue=https%3A%2F%2Fmyaccount.google.com%2F"]
    guard task.terminationStatus == 0, endings.contains(where: { command == prefix + $0 }),
          !instance.isTerminated, NSRunningApplication(processIdentifier: pid)?.launchDate == started else { return false }
    return instance.terminate()
}

let args = Array(CommandLine.arguments.dropFirst())
if args == ["--fonts"] {
    output(fontRecords())
} else if args.count == 4, args[0] == "--open-google-login" {
    let executable = URL(fileURLWithPath: args[1])
    let appURL = executable.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    let profile = URL(fileURLWithPath: args[2], isDirectory: true).standardizedFileURL
    let accountChooser = "https://accounts.google.com/AccountChooser?continue=https%3A%2F%2Fmyaccount.google.com%2F"
    guard let browser = Bundle(url: appURL), browser.executableURL?.standardizedFileURL.path == executable.standardizedFileURL.path,
          ["com.google.Chrome", "com.microsoft.edgemac"].contains(browser.bundleIdentifier ?? ""),
          profile.lastPathComponent == "browser-profile", args[3] == accountChooser else { exit(2) }
    let config = NSWorkspace.OpenConfiguration()
    config.createsNewApplicationInstance = true
    config.activates = true
    config.addsToRecentItems = false
    config.arguments = ["--user-data-dir=\(profile.path)", "--no-first-run", "--no-default-browser-check",
                        "--disable-background-mode", "--new-window", accountChooser]
    NSWorkspace.shared.openApplication(at: appURL, configuration: config) { instance, error in
        guard error == nil, let instance, instance.processIdentifier > 0 else { exit(1) }
        print(instance.processIdentifier)
        exit(0)
    }
    RunLoop.main.run()
} else if args.count == 3, args[0] == "--close-google-login", let pid = pid_t(args[1]), pid > 0 {
    exit(closeGoogleLogin(pid, profile: URL(fileURLWithPath: args[2], isDirectory: true).standardizedFileURL) ? 0 : 1)
} else if args == ["--request-access"] {
    let options = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true]
    output(["trusted": AXIsProcessTrustedWithOptions(options as CFDictionary)])
} else if args.count == 2, ["--studio", "--show-studio"].contains(args[0]),
          args[1].range(of: #"\AUC[A-Za-z0-9_-]{22}\z"#, options: .regularExpression) != nil {
    AXUIElementSetMessagingTimeout(AXUIElementCreateSystemWide(), 0.3)
    let reader = StudioReader(channel: args[1])
    if args[0] == "--show-studio" { exit(reader.showStudio()) }
    let owner = getppid()
    for event in [SIGTERM, SIGINT, SIGPIPE] { signal(event, SIG_IGN) }
    let signals = [SIGTERM, SIGINT].map { number -> DispatchSourceSignal in
        let source = DispatchSource.makeSignalSource(signal: number, queue: .main)
        source.setEventHandler { reader.releaseBrowser(); exit(0) }
        source.resume()
        return source
    }
    func publish() {
        if getppid() != owner { reader.releaseBrowser(); exit(0) }
        autoreleasepool {
            let sample = reader.sample()
            var event = ["status": sample.status]
            event["count"] = sample.count
            guard var data = try? JSONSerialization.data(withJSONObject: event) else { return }
            data.append(10)
            do { try FileHandle.standardOutput.write(contentsOf: data) }
            catch { reader.releaseBrowser(); exit(0) }
        }
    }
    publish()
    let timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { _ in publish() }
    withExtendedLifetime((signals, timer)) { RunLoop.main.run() }
} else {
    exit(2)
}
