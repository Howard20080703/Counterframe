import AppKit

struct NativePreferences: Equatable {
    let language: String
    let theme: String

    init?(_ values: [String: String]) {
        guard let language = values["language"], ["system", "en", "zh-Hant"].contains(language),
              let theme = values["theme"], ["system", "dark", "light"].contains(theme) else { return nil }
        self.language = language
        self.theme = theme
    }

    static func load() -> Self {
        let base = ProcessInfo.processInfo.environment["COUNTERFRAME_DATA_DIR"].map { URL(fileURLWithPath: $0) }
            ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("Counterframe")
        let file = base.appendingPathComponent("studio-desktop-3.3/interface.json")
        if let data = try? Data(contentsOf: file),
           let values = try? JSONDecoder().decode([String: String].self, from: data),
           let result = Self(values) { return result }
        return Self(["language": "system", "theme": "system"])!
    }

    func text(_ zh: String, _ en: String) -> String {
        let preferred = language == "system" ? Locale.preferredLanguages.first { tag in
            let base = tag.lowercased().split(separator: "-").first
            return base == "zh" || base == "en"
        } ?? "en" : language
        return preferred.lowercased().hasPrefix("zh") ? zh : en
    }

    var appearance: NSAppearance? {
        switch theme {
        case "dark": return NSAppearance(named: .darkAqua)
        case "light": return NSAppearance(named: .aqua)
        default: return nil
        }
    }
}
