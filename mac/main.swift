// Clock: the grandfather clock as a live desktop wallpaper.
// One borderless window per screen at wallpaper level (desktop icons stay on top, clicks go to the desktop).
// Calendar (optional): put your secret iCal address in ~/Clock/ical.txt. No file, no calendar.
import Cocoa
import WebKit
import ServiceManagement

final class App: NSObject, NSApplicationDelegate {
    var windows: [NSWindow] = []
    var webs: [WKWebView] = []
    var item: NSStatusItem!
    var view = UserDefaults.standard.string(forKey: "view") ?? "tower"
    let page = Bundle.main.url(forResource: "clock-desktop", withExtension: "html")!
    let icalFile = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Clock/ical.txt")

    func applicationDidFinishLaunching(_ n: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button!.title = "🕰"
        let menu = NSMenu()
        for (v, name) in [("tower", "Tower"), ("clock", "Clock"), ("movement:train", "Movement"), ("movement:dial", "Under the dial"), ("movement:cal", "Calendar work"), ("movement:cuckoo", "Cuckoo work")] {
            let m = NSMenuItem(title: name, action: #selector(pick(_:)), keyEquivalent: "")
            m.representedObject = v; m.target = self; menu.addItem(m)
        }
        menu.addItem(.separator())
        let cal = NSMenuItem(title: "Calendar link…", action: #selector(editCalendar), keyEquivalent: ",")
        cal.target = self; menu.addItem(cal)
        let login = NSMenuItem(title: "Start at login", action: #selector(toggleLogin(_:)), keyEquivalent: "")
        login.target = self; login.state = SMAppService.mainApp.status == .enabled ? .on : .off; menu.addItem(login)
        menu.addItem(NSMenuItem(title: "Quit Clock", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        item.menu = menu
        build()
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.build() }
        Timer.scheduledTimer(withTimeInterval: 300, repeats: true) { [weak self] _ in self?.calendar() }
    }

    func build() {
        windows.forEach { $0.close() }; windows = []; webs = []
        for screen in NSScreen.screens {
            let w = NSWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
            w.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)))
            w.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
            w.ignoresMouseEvents = true
            w.isReleasedWhenClosed = false
            w.backgroundColor = NSColor(srgbRed: 0.75, green: 0.65, blue: 0.52, alpha: 1)
            let cfg = WKWebViewConfiguration()
            let top = screen.frame.maxY - screen.visibleFrame.maxY, bot = screen.visibleFrame.minY - screen.frame.minY   // menu bar and Dock
            cfg.userContentController.addUserScript(WKUserScript(source: "window.NATIVE_CLOCK=true", injectionTime: .atDocumentStart, forMainFrameOnly: true))
            let insets = "document.documentElement.style.setProperty('--top','\(Int(top))px');document.documentElement.style.setProperty('--bot','\(Int(bot))px')"
            cfg.userContentController.addUserScript(WKUserScript(source: insets, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
            let web = WKWebView(frame: w.contentView!.bounds, configuration: cfg)
            web.autoresizingMask = [.width, .height]
            w.contentView!.addSubview(web)
            w.setFrame(screen.frame, display: true)
            w.orderBack(nil)
            windows.append(w); webs.append(web)
        }
        load()
    }

    func load() {
        var c = URLComponents(url: page, resolvingAgainstBaseURL: false)!
        let parts = view.split(separator: ":").map(String.init)   // "movement:dial" -> #movement, ?part=dial
        c.fragment = parts[0]
        c.queryItems = parts.count > 1 ? [URLQueryItem(name: "part", value: parts[1])] : nil
        for web in webs { web.loadFileURL(c.url!, allowingReadAccessTo: page.deletingLastPathComponent()) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { self.calendar() }
    }

    // The app downloads the .ics itself and hands the text to the page.
    func calendar() {
        guard let s = try? String(contentsOf: icalFile, encoding: .utf8) else { return }   // no file: no calendar
        let link = s.trimmingCharacters(in: .whitespacesAndNewlines)
        precondition(!link.isEmpty, "~/Clock/ical.txt is empty")
        let url = URL(string: link)!
        URLSession.shared.dataTask(with: url) { data, resp, err in
            precondition(err == nil, "iCal download failed: \(err!)")
            precondition((resp as! HTTPURLResponse).statusCode == 200, "iCal link answered \((resp as! HTTPURLResponse).statusCode)")
            let text = String(data: data!, encoding: .utf8)!
            let js = try! JSONSerialization.data(withJSONObject: [text], options: [])
            let arg = String(data: js, encoding: .utf8)!.dropFirst().dropLast()
            DispatchQueue.main.async { self.webs.forEach { $0.evaluateJavaScript("icsUse(\(arg),'From your iCal link')") } }
        }.resume()
    }

    // A small window to paste the secret iCal address; saved to ~/Clock/ical.txt. Empty clears it.
    @objc func editCalendar() {
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert()
        a.messageText = "Calendar link"
        a.informativeText = "Paste your calendar's secret address in iCal format (Google Calendar → Settings → your calendar → Integrate calendar). Leave empty for no calendar."
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 420, height: 24))
        field.placeholderString = "https://calendar.google.com/calendar/ical/…/basic.ics"
        field.stringValue = (try? String(contentsOf: icalFile, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        a.accessoryView = field
        a.addButton(withTitle: "Save"); a.addButton(withTitle: "Cancel")
        a.window.initialFirstResponder = field
        guard a.runModal() == .alertFirstButtonReturn else { return }
        let link = field.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        if link.isEmpty { try? FileManager.default.removeItem(at: icalFile); load(); return }
        precondition(link.hasPrefix("https://"), "Calendar link must start with https://")
        try! FileManager.default.createDirectory(at: icalFile.deletingLastPathComponent(), withIntermediateDirectories: true)
        try! link.write(to: icalFile, atomically: true, encoding: .utf8)
        load()
    }

    @objc func pick(_ m: NSMenuItem) { view = m.representedObject as! String; UserDefaults.standard.set(view, forKey: "view"); load() }

    @objc func toggleLogin(_ m: NSMenuItem) {
        if SMAppService.mainApp.status == .enabled { try! SMAppService.mainApp.unregister(); m.state = .off }
        else { try! SMAppService.mainApp.register(); m.state = .on }
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
