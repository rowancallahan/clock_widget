// Clock: the pre-rendered study with the live grandfather clock as a desktop wallpaper (the web build of scene/gpurender/run.sh sprites,
// bundled as Resources/web by build.sh). Menu-bar item: Desktop = one borderless window per screen at wallpaper level (desktop icons stay on top,
// clicks go to the desktop); Full screen = a normal-level borderless window over the main screen, menu bar and Dock hidden, Esc back to Desktop.
// Calendar (optional): put your secret iCal address in ~/Clock/ical.txt. No file, no calendar. The app downloads it every 5 min and hands the
// text to the page (setCalendarICS): the page itself never touches the network.
import Cocoa
import WebKit
import ServiceManagement

// Borderless windows cannot become key by default: the full-screen one must, to get Esc.
final class ClockWindow: NSWindow {
    var onEscape: (() -> Void)?
    override var canBecomeKey: Bool { true }
    override func cancelOperation(_ sender: Any?) { onEscape?() }   // Esc
    override func keyDown(with e: NSEvent) { if e.keyCode == 53 { onEscape?() } else { super.keyDown(with: e) } }
}

final class App: NSObject, NSApplicationDelegate {
    var mode = Mode(rawValue: UserDefaults.standard.string(forKey: "mode") ?? "") ?? .desktop
    var modeItems: [Mode: NSMenuItem] = [:]
    var windows: [NSWindow] = []
    var webs: [WKWebView] = []
    var item: NSStatusItem!
    let page = Bundle.main.url(forResource: "index", withExtension: "html", subdirectory: "web")!
    let icalFile = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Clock/ical.txt")

    func applicationDidFinishLaunching(_ n: Notification) {
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button!.title = "🕰"
        let menu = NSMenu()
        for m in Mode.allCases {   // Desktop (wallpaper) or Full screen (Esc returns to Desktop); both show the same web build
            let it = NSMenuItem(title: m.title, action: #selector(pickMode(_:)), keyEquivalent: m == .fullscreen ? "f" : "")
            it.representedObject = m.rawValue; it.target = self; menu.addItem(it); modeItems[m] = it
        }
        menu.addItem(.separator())
        let cal = NSMenuItem(title: "Calendar link…", action: #selector(editCalendar), keyEquivalent: ",")
        cal.target = self; menu.addItem(cal)
        let login = NSMenuItem(title: "Start at login", action: #selector(toggleLogin(_:)), keyEquivalent: "")
        login.target = self; login.state = SMAppService.mainApp.status == .enabled ? .on : .off; menu.addItem(login)
        menu.addItem(NSMenuItem(title: "Quit Clock", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        item.menu = menu
        NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] e in   // Esc even when the web view is first responder
            guard let self, e.keyCode == 53, self.mode == .fullscreen else { return e }
            self.setMode(.desktop); return nil
        }
        build()
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.build() }
        Timer.scheduledTimer(withTimeInterval: 300, repeats: true) { [weak self] _ in self?.calendar() }
    }

    func build() {
        windows.forEach { $0.close() }; windows = []; webs = []
        for (m, it) in modeItems { it.state = m == mode ? .on : .off }
        NSApp.presentationOptions = mode == .fullscreen ? [.hideDock, .hideMenuBar] : []
        let screens = mode == .fullscreen ? [NSScreen.main!] : NSScreen.screens   // full screen: the screen with the key window
        for screen in screens {
            let sp = spec(mode, screen: screen.frame)
            let w = ClockWindow(contentRect: sp.frame, styleMask: .borderless, backing: .buffered, defer: false)
            w.level = sp.level; w.collectionBehavior = sp.behavior; w.ignoresMouseEvents = sp.ignoresMouse
            w.isReleasedWhenClosed = false
            w.onEscape = { [weak self] in self?.setMode(.desktop) }
            w.backgroundColor = NSColor(srgbRed: 0.75, green: 0.65, blue: 0.52, alpha: 1)
            let cfg = WKWebViewConfiguration()
            let web = WKWebView(frame: w.contentView!.bounds, configuration: cfg)
            web.autoresizingMask = [.width, .height]
            w.contentView!.addSubview(web)
            w.setFrame(sp.frame, display: true)
            if mode == .fullscreen { NSApp.activate(ignoringOtherApps: true); w.makeKeyAndOrderFront(nil) } else { w.orderBack(nil) }
            precondition(w.level == sp.level && w.frame == sp.frame, "window level/frame differ from the \(mode) spec")
            windows.append(w); webs.append(web)
        }
        load()
    }

    func load() {
        for web in webs { web.loadFileURL(page, allowingReadAccessTo: page.deletingLastPathComponent()) }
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
            // the last good calendar for the screensaver (scene-mac's .saver reads it, also when this app is not running):
            // ~/Library/Application Support/Clock/calendar.ics and the same path inside legacyScreenSaver's sandbox container
            let home = FileManager.default.homeDirectoryForCurrentUser
            for base in ["", "Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data/"] {
                let d = home.appendingPathComponent(base + "Library/Application Support/Clock")
                try! FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
                try! text.write(to: d.appendingPathComponent("calendar.ics"), atomically: true, encoding: .utf8)
            }
            let js = try! JSONSerialization.data(withJSONObject: [text], options: [])
            let arg = String(data: js, encoding: .utf8)!.dropFirst().dropLast()
            DispatchQueue.main.async { self.webs.forEach { $0.evaluateJavaScript("setCalendarICS(\(arg))") } }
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

    @objc func pickMode(_ it: NSMenuItem) { setMode(Mode(rawValue: it.representedObject as! String)!) }

    func setMode(_ m: Mode) { mode = m; UserDefaults.standard.set(m.rawValue, forKey: "mode"); build() }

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
