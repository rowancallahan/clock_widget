// Clock: the pre-rendered study with the live grandfather clock as a desktop wallpaper (the web build of scene/gpurender/run.sh sprites,
// bundled as Resources/web by build.sh). Menu-bar item: Desktop = one borderless window per screen at wallpaper level (desktop icons stay on top,
// clicks go to the desktop); Full screen = a normal-level borderless window over the main screen, menu bar and Dock hidden, Esc back to Desktop.
// Calendar (optional): put your secret iCal address in ~/Clock/ical.txt. No file, no calendar. The app downloads it every 5 min and hands the
// text to the page (setCalendarICS): the page itself never touches the network.
// Pomodoro (menu: Start 25 min, Break 5 min, Long break 15 min, Stop; full screen: P start/pause, B break, Esc stop): state in UserDefaults,
// handed to the page after every load (setPomodoro); at the end a notification, the Glass chime and an offer of the break.
import Cocoa
import WebKit
import ServiceManagement
import UserNotifications

// Pomodoro state, kept by the app (UserDefaults "pomodoro") and handed to every page load: setPomodoro({start, end, kind}) in epoch ms,
// {kind, paused: remaining ms} while paused, null when stopped. The page draws it as an outer-band wedge on the dial.
struct Pomodoro: Codable { var kind: String; var start: Double; var end: Double; var paused: Double?   // paused: remaining ms
    static let minutes = ["work": 25.0, "break": 5.0, "long": 15.0]
    static func now() -> Double { Date().timeIntervalSince1970 * 1000 }
    static func new(_ kind: String) -> Pomodoro { let t = now(); return Pomodoro(kind: kind, start: t, end: t + minutes[kind]! * 60_000, paused: nil) }
    var js: String { paused != nil ? "{kind:'\(kind)',paused:\(Int(paused!))}" : "{kind:'\(kind)',start:\(Int(start)),end:\(Int(end))}" }
}

// Borderless windows cannot become key by default: the full-screen one must, to get Esc.
final class ClockWindow: NSWindow {
    var onEscape: (() -> Void)?
    override var canBecomeKey: Bool { true }
    override func cancelOperation(_ sender: Any?) { onEscape?() }   // Esc
    override func keyDown(with e: NSEvent) { if e.keyCode == 53 { onEscape?() } else { super.keyDown(with: e) } }
}

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    var pomo: Pomodoro? = (UserDefaults.standard.data(forKey: "pomodoro")).flatMap { try? JSONDecoder().decode(Pomodoro.self, from: $0) }
    var pomoTimer: Timer?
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
        for (title, kind) in [("Start 25 min", "work"), ("Break 5 min", "break"), ("Long break 15 min", "long")] {
            let it = NSMenuItem(title: title, action: #selector(pomoMenu(_:)), keyEquivalent: ""); it.representedObject = kind; it.target = self; menu.addItem(it)
        }
        let stop = NSMenuItem(title: "Stop", action: #selector(pomoStop), keyEquivalent: ""); stop.target = self; menu.addItem(stop)
        menu.addItem(.separator())
        let cal = NSMenuItem(title: "Calendar link…", action: #selector(editCalendar), keyEquivalent: ",")
        cal.target = self; menu.addItem(cal)
        let login = NSMenuItem(title: "Start at login", action: #selector(toggleLogin(_:)), keyEquivalent: "")
        login.target = self; login.state = SMAppService.mainApp.status == .enabled ? .on : .off; menu.addItem(login)
        menu.addItem(NSMenuItem(title: "Quit Clock", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        item.menu = menu
        NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] e in   // full-screen keys (also when the web view is first responder)
            guard let self, self.mode == .fullscreen else { return e }
            let ch = e.charactersIgnoringModifiers?.lowercased() ?? ""
            switch (e.keyCode, ch) {
            case (53, _): if self.pomo != nil { self.setPomo(nil) } else { self.setMode(.desktop) }   // Esc: stop the Pomodoro, else leave full screen
            case (_, "p"): self.pauseOrStart()
            case (_, "b"): self.setPomo(.new("break"))
            default: return e
            }
            return nil
        }
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        if let p = pomo, p.paused == nil, p.end <= Pomodoro.now() { setPomo(nil) } else { schedulePomo() }   // expired while the app was not running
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
            web.navigationDelegate = self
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

    // ---- Pomodoro
    func webView(_ web: WKWebView, didFinish nav: WKNavigation!) { web.evaluateJavaScript("setPomodoro(\(pomo?.js ?? "null"))") }   // after every (re)load

    @objc func pomoMenu(_ it: NSMenuItem) { setPomo(.new(it.representedObject as! String)) }
    @objc func pomoStop() { setPomo(nil) }

    func pauseOrStart() {
        guard var p = pomo else { setPomo(.new("work")); return }
        let t = Pomodoro.now()
        if let rem = p.paused { p.start = t; p.end = t + rem; p.paused = nil } else { p.paused = max(1, p.end - t) }
        setPomo(p)
    }

    func setPomo(_ p: Pomodoro?) {
        pomo = p
        if let p { UserDefaults.standard.set(try! JSONEncoder().encode(p), forKey: "pomodoro") } else { UserDefaults.standard.removeObject(forKey: "pomodoro") }
        webs.forEach { $0.evaluateJavaScript("setPomodoro(\(p?.js ?? "null"))") }
        let home = FileManager.default.homeDirectoryForCurrentUser   // for the screensaver, next to calendar.ics
        for base in ["", "Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data/"] {
            let d = home.appendingPathComponent(base + "Library/Application Support/Clock")
            try! FileManager.default.createDirectory(at: d, withIntermediateDirectories: true)
            try! (p.map { String(data: try! JSONEncoder().encode($0), encoding: .utf8)! } ?? "null").write(to: d.appendingPathComponent("pomodoro.json"), atomically: true, encoding: .utf8)
        }
        schedulePomo()
    }

    func schedulePomo() {
        pomoTimer?.invalidate(); pomoTimer = nil
        guard let p = pomo, p.paused == nil else { return }
        pomoTimer = Timer.scheduledTimer(withTimeInterval: max(0, (p.end - Pomodoro.now()) / 1000), repeats: false) { [weak self] _ in self?.pomoDone(p.kind) }
    }

    func pomoDone(_ kind: String) {   // notification + soft chime, then offer the break (after work) or the next work block
        setPomo(nil)
        let c = UNMutableNotificationContent(); c.title = kind == "work" ? "Pomodoro done" : "Break over"; c.body = kind == "work" ? "Time for a break." : "Ready for the next Pomodoro?"
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: "pomodoro", content: c, trigger: nil))
        NSSound(named: NSSound.Name("Glass"))!.play()
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert(); a.messageText = c.title; a.informativeText = c.body
        let options = kind == "work" ? [("Break 5 min", "break"), ("Long break 15 min", "long")] : [("Start 25 min", "work")]
        for (t, _) in options { a.addButton(withTitle: t) }
        a.addButton(withTitle: "Not now")
        let r = a.runModal().rawValue - NSApplication.ModalResponse.alertFirstButtonReturn.rawValue
        if r < options.count { setPomo(.new(options[r].1)) }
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
app.mainMenu = mainMenu()
app.run()
