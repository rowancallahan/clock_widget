// Clock Scene: the pre-rendered study with the live grandfather clock as a desktop wallpaper (the web build of scene/gpurender/run.sh sprites,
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

// ~/Library/Logs/Clock Scene.log: reloads, screen changes, failed downloads, load. Started afresh when it passes 1 MB.
let logURL = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Clock Scene.log")
func log(_ s: String) {
    let line = Data("\(ISO8601DateFormatter().string(from: Date())) \(s)\n".utf8); print(s)
    if let h = try? FileHandle(forWritingTo: logURL) { if h.seekToEndOfFile() > 1_000_000 { h.truncateFile(atOffset: 0) }; try? h.write(contentsOf: line); h.closeFile() } else { try? line.write(to: logURL) }
}

func bare(_ s: String) -> String { s.split(whereSeparator: \.isNewline).filter { !$0.hasPrefix("DTSTAMP") }.joined(separator: "\n") }   // Google stamps every download anew

func usage(_ pid: pid_t) -> (cpu: Double, mb: Double)? {   // CPU seconds so far and memory of one of the clock's processes
    var u = rusage_info_v4(), tb = mach_timebase_info_data_t(); mach_timebase_info(&tb)
    let ok = withUnsafeMutablePointer(to: &u) { $0.withMemoryRebound(to: rusage_info_t?.self, capacity: 1) { proc_pid_rusage(pid, RUSAGE_INFO_V4, $0) } }
    return ok != 0 ? nil : (Double(u.ri_user_time + u.ri_system_time) * Double(tb.numer) / Double(tb.denom) / 1e9, Double(u.ri_phys_footprint) / 1e6)
}

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandler, NSMenuDelegate {
    var pomo: Pomodoro? = (UserDefaults.standard.data(forKey: "pomodoro")).flatMap { try? JSONDecoder().decode(Pomodoro.self, from: $0) }
    var pomoTimer: Timer?
    var mode = Mode(rawValue: UserDefaults.standard.string(forKey: "mode") ?? "") ?? .desktop
    var modeItems: [Mode: NSMenuItem] = [:]
    var windows: [NSWindow] = []
    var webs: [WKWebView] = []
    var backs: [NSImageView] = []       // the last picture, behind each page: a reload never shows white
    var ics: String?, icsSent = Date.distantPast, calendarNote = ""
    var noteStamp = "", notesJS = ""
    var ready = Set<ObjectIdentifier>()   // pages that have loaded; the others get the calendar when they have (didFinish)
    var deaths = 0, rich = UserDefaults.standard.object(forKey: "rich") as? Bool ?? true   // Light: only the hands and the light of day. Rich: also the swinging pendulum and the quiet movement (alive.js)
    var icsAt: Date?, icsInfo = "", icsLogged = "", icsTask: URLSessionDataTask?
    var strength = UserDefaults.standard.object(forKey: "strength") as? Double ?? 1, slider: NSSlider!, sliderText: NSTextField!   // of the quiet movement: 0 off, 1 normal, 8 exaggerated
    var richItems: [NSMenuItem] = [], useItem: NSMenuItem!, calItem: NSMenuItem!
    var lastUse: (at: Date, cpu: [pid_t: Double]) = (Date(), [:])
    var pendingScreens: DispatchWorkItem?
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
        for (title, kind) in [("Start 25 min: one day of work", "work"), ("Break 5 min", "break"), ("Long break 15 min", "long")] {
            let it = NSMenuItem(title: title, action: #selector(pomoMenu(_:)), keyEquivalent: ""); it.representedObject = kind; it.target = self; menu.addItem(it)
        }
        let stop = NSMenuItem(title: "Stop", action: #selector(pomoStop), keyEquivalent: ""); stop.target = self; menu.addItem(stop)
        menu.addItem(.separator())
        let cal = NSMenuItem(title: "Calendar link…", action: #selector(editCalendar), keyEquivalent: ",")
        cal.target = self; menu.addItem(cal)
        calItem = cal
        let edit = NSMenuItem(title: "Edit notes…", action: #selector(editNotes), keyEquivalent: ""); edit.target = self; menu.addItem(edit)
        let look = Timer(timeInterval: 2, repeats: true) { [weak self] _ in self?.readNotes() }; look.tolerance = 1; RunLoop.main.add(look, forMode: .common)
        for (n, title) in ["Light: clock hands only", "Rich: pendulum and quiet movement"].enumerated() {
            let it = NSMenuItem(title: title, action: #selector(pickRich(_:)), keyEquivalent: ""); it.tag = n; it.target = self; it.state = (n == 1) == rich ? .on : .off; menu.addItem(it); richItems.append(it)
        }
        let box = NSView(frame: NSRect(x: 0, y: 0, width: 290, height: 46)), it = NSMenuItem(); it.view = box; menu.addItem(it)
        sliderText = NSTextField(labelWithString: "Quiet movement"); sliderText.frame = NSRect(x: 22, y: 25, width: 260, height: 17); sliderText.font = .menuFont(ofSize: 0); box.addSubview(sliderText)
        slider = NSSlider(value: strength, minValue: 0, maxValue: 8, target: self, action: #selector(slide)); slider.frame = NSRect(x: 22, y: 3, width: 246, height: 22); slider.isContinuous = true; box.addSubview(slider)
        NotificationCenter.default.addObserver(forName: .NSProcessInfoPowerStateDidChange, object: nil, queue: .main) { [weak self] _ in self?.webs.forEach { $0.evaluateJavaScript(self!.motion) } }
        useItem = NSMenuItem(title: "Measuring…", action: nil, keyEquivalent: ""); menu.addItem(useItem); menu.delegate = self
        let login = NSMenuItem(title: "Start at login", action: #selector(toggleLogin(_:)), keyEquivalent: "")
        login.target = self; login.state = SMAppService.mainApp.status == .enabled ? .on : .off; menu.addItem(login)
        menu.addItem(NSMenuItem(title: "Quit Clock Scene", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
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
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.screensChanged() }
        let five = Timer(timeInterval: 300, repeats: true) { [weak self] _ in self?.calendar(); self?.keepPicture(); self?.deaths = 0; log(self?.useText() ?? "") }
        RunLoop.main.add(five, forMode: .common)   // also while an alert waits for an answer
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
            log("woke"); self?.schedulePomo(); DispatchQueue.main.asyncAfter(deadline: .now() + 20) { self?.calendar() } }   // the network needs a moment
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in _ = self?.useText(); DispatchQueue.main.asyncAfter(deadline: .now() + 60) { log("first minute: " + (self?.useText() ?? "")); self?.movementText() } }
        share("\(rich)", "rich"); log("started"); readNotes(); calendar()
    }

    // One window with one page per screen, made once. A mode switch or a moved screen only changes the windows: the pages keep running.
    // macOS also reports "screen changes" for the Dock, the lid and displays going to sleep, often in bursts.
    func screensChanged() {
        pendingScreens?.cancel()
        let w = DispatchWorkItem { [weak self] in
            guard let self, !NSScreen.screens.isEmpty else { return }
            if NSScreen.screens.count != self.windows.count { log("screens: \(self.windows.count) -> \(NSScreen.screens.count), new windows"); self.build() } else { self.place() }
        }
        pendingScreens = w; DispatchQueue.main.asyncAfter(deadline: .now() + 1, execute: w)
    }

    func place() {
        if NSScreen.screens.count != windows.count { if !NSScreen.screens.isEmpty { build() }; return }   // a screen came or went a moment ago   // every window to its screen, in the current mode (full screen: the screen in use; the others stay wallpaper)
        for (m, it) in modeItems { it.state = m == mode ? .on : .off }
        let main = NSScreen.screens.firstIndex { $0 == NSScreen.main } ?? 0
        NSApp.presentationOptions = mode == .fullscreen ? [.hideDock, .hideMenuBar] : []
        for (i, screen) in NSScreen.screens.enumerated() {
            let w = windows[i], m = mode == .fullscreen && i == main ? Mode.fullscreen : .desktop, sp = spec(m, screen: screen.frame)
            if w.level != sp.level { w.level = sp.level }
            w.collectionBehavior = sp.behavior; w.ignoresMouseEvents = sp.ignoresMouse
            if w.frame != sp.frame { log("window \(i): \(w.frame) -> \(sp.frame)"); w.setFrame(sp.frame, display: true) }
            if m == .fullscreen { NSApp.activate(ignoringOtherApps: true); w.makeKeyAndOrderFront(nil) } else { w.orderBack(nil) }
            if w.level != sp.level || w.frame != sp.frame { log("WINDOW \(i) is at \(w.frame) level \(w.level.rawValue), wanted \(sp.frame) level \(sp.level.rawValue)") }
        }
    }

    func build() {
        let old = windows, pictures = backs.map(\.image); windows = []; webs = []; backs = []
        for (i, screen) in NSScreen.screens.enumerated() {
            let w = ClockWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
            w.isReleasedWhenClosed = false
            w.onEscape = { [weak self] in self?.setMode(.desktop) }
            w.backgroundColor = NSColor(srgbRed: 0.16, green: 0.12, blue: 0.09, alpha: 1)
            let back = NSImageView(frame: w.contentView!.bounds), web = WKWebView(frame: w.contentView!.bounds, configuration: WKWebViewConfiguration())
            back.imageScaling = .scaleAxesIndependently; back.image = i < pictures.count ? pictures[i] : pictures.first ?? nil
            web.setValue(false, forKey: "drawsBackground")   // see-through until the page has drawn, so the last picture shows
            web.navigationDelegate = self; web.configuration.userContentController.add(self, name: "fail")
            for v in [back, web] { v.autoresizingMask = [.width, .height]; w.contentView!.addSubview(v) }
            windows.append(w); webs.append(web); backs.append(back)
        }
        setScripts(); place(); old.forEach { $0.close() }; webs.forEach(load)
    }

    func load(_ web: WKWebView) { ready.remove(ObjectIdentifier(web)); web.loadFileURL(page, allowingReadAccessTo: page.deletingLastPathComponent()) }

    // Run by the page itself at every load, also when WebKit reloads it: see-through page, the saved calendar instead of the sample one.
    func setScripts() {
        var js = ["document.documentElement.appendChild(Object.assign(document.createElement('style'),{textContent:'html,body{background:transparent!important}'}))"]
        js[0] += ";window.CALENDAR_OVERRIDE=[]"   // never the page's sample meetings
        if FileManager.default.fileExists(atPath: icalFile.path) {
            ics = ics ?? (try? String(contentsOf: support[0].appendingPathComponent("calendar.ics"), encoding: .utf8))
            if let ics { js.append("try{setCalendarICS(\(quoted(ics)))}catch(e){console.error(e)}") }
        }
        if !notesJS.isEmpty { js.append("try{\(notesJS)}catch(e){console.error(e)}") }
        for web in webs {
            let c = web.configuration.userContentController; c.removeAllUserScripts()
            for (i, s) in js.enumerated() { c.addUserScript(WKUserScript(source: s, injectionTime: i == 0 ? .atDocumentStart : .atDocumentEnd, forMainFrameOnly: true)) }
        }
    }
    func quoted(_ s: String) -> String { String(String(data: try! JSONSerialization.data(withJSONObject: [s]), encoding: .utf8)!.dropFirst().dropLast()) }

    // macOS ended the page's process (memory, a crash): the last picture stays, the page comes back after 1, 2, 4 … 64 s
    func webViewWebContentProcessDidTerminate(_ web: WKWebView) {
        again(web, "PAGE DIED")
    }
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { if let web = m.webView { again(web, "PAGE ERROR \(m.body)") } }
    func again(_ web: WKWebView, _ why: String) {
        deaths += 1; log("\(why) (\(deaths)): \(useText())")
        DispatchQueue.main.asyncAfter(deadline: .now() + pow(2, Double(min(deaths, 7) - 1))) { [weak self] in self?.load(web) }
    }

    func keepPicture() {
        let c = WKSnapshotConfiguration(); c.snapshotWidth = 1440
        for (web, back) in zip(webs, backs) where web.window?.occlusionState.contains(.visible) == true {
            web.evaluateJavaScript("document.documentElement.dataset.ready==='1'&&!document.hidden") { ok, _ in
                if ok as? Bool == true { web.takeSnapshot(with: c) { im, _ in if let im { back.image = im } } } }
        }
    }

    // ---- what it costs: the app, its page(s) and their graphics process. Percent of one processor core, since the last look
    func useText() -> String {
        var pids: Set<pid_t> = [getpid()], cpu: [pid_t: Double] = [:], mb = 0.0
        for web in webs { for k in ["webProcessIdentifier", "gpuProcessIdentifier"] where web.responds(to: Selector("_" + k)) { if let p = web.value(forKey: k) as? pid_t, p > 0 { pids.insert(p) } } }
        for p in pids { if let u = usage(p) { cpu[p] = u.cpu; mb += u.mb } }
        let dt = Date().timeIntervalSince(lastUse.at), used = cpu.reduce(0) { $0 + max(0, $1.value - (lastUse.cpu[$1.key] ?? $1.value)) }
        if dt > 1 { lastUse = (Date(), cpu) }
        return String(format: "Uses %.1f %% of one core, %.0f MB", used / max(dt, 1) * 100, mb)
    }
    func menuWillOpen(_ menu: NSMenu) { useItem.title = useText(); calTitle(); calendar(); movementText() }   // also look for changes now
    func calTitle() {   // after a check: what the dial shows, or what went wrong
        let t = icsAt.map { DateFormatter.localizedString(from: $0, dateStyle: .none, timeStyle: .short) }
        calItem.title = "Calendar link…" + (calendarNote.isEmpty && t != nil ? " (checked \(t!)\(icsInfo))" : calendarNote)
    }
    func calInfo() {
        webs.first?.evaluateJavaScript("calendarInfo()") { d, _ in
            guard let d = d as? [String: Any], let n = d["next"] as? Int, let bad = d["skipped"] as? [String] else { return }
            self.icsInfo = ": \(n) meeting\(n == 1 ? "" : "s") in the next 12 hours" + (bad.isEmpty ? "" : ", \(bad.count) not readable"); self.calTitle(); if self.icsInfo != self.icsLogged { self.icsLogged = self.icsInfo; log("calendar" + self.icsInfo) }
            if !bad.isEmpty { log("calendar: \(bad.count) events not readable, first: \(bad[0].components(separatedBy: ": ").dropFirst().joined(separator: ": "))") }   // no titles in the log
        }
    }

    var motion: String { let on = rich && !ProcessInfo.processInfo.isLowPowerModeEnabled; return "setSwing(\(on));setAlive(\(on ? strength : 0))" }   // Low Power Mode: Light
    @objc func slide() { strength = slider.doubleValue; UserDefaults.standard.set(strength, forKey: "strength"); webs.forEach { $0.evaluateJavaScript(motion) }; DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) { self.movementText() } }
    func movementText() {   // is it really being drawn? Two counts of the page's frames, a second apart
        slider.isEnabled = rich; guard let web = webs.first else { return }; let js = "aliveInfo()"
        web.evaluateJavaScript(js) { a, _ in DispatchQueue.main.async {
            let t = Timer(timeInterval: 1, repeats: false) { [weak self] _ in web.evaluateJavaScript(js) { b, e in
                guard let self else { return }; let a = a as? [String: Any], b = b as? [String: Any], n = (b?["frames"] as? Int ?? 0) - (a?["frames"] as? Int ?? 0)
                self.sliderText.stringValue = "Quiet movement: " + (!self.rich ? "off in Light" : ProcessInfo.processInfo.isLowPowerModeEnabled ? "off in Low Power Mode" : b?["webgl"] as? Bool == false ? "no graphics chip" : self.strength == 0 ? "off" : n > 0 ? String(format: "strength %.1f, drawing", self.strength) : "NOT DRAWING")
                log("movement: \(self.sliderText.stringValue), \(n) frames a second \(e.map { "\($0)" } ?? "")") } }
            RunLoop.main.add(t, forMode: .common) } }   // also while the menu is open
    }
    @objc func pickRich(_ it: NSMenuItem) { rich = it.tag == 1; UserDefaults.standard.set(rich, forKey: "rich"); share("\(rich)", "rich"); richItems.forEach { $0.state = ($0.tag == 1) == rich ? .on : .off }; webs.forEach { $0.evaluateJavaScript(motion) } }

    // The clock's own folder and the same path in the screensaver's sandbox, which it reads
    let support = ["", "Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data/"].map {
        FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent($0 + "Library/Application Support/Clock") }
    func share(_ text: String, _ name: String) {
        for d in support {
            if d != support[0] && !FileManager.default.fileExists(atPath: d.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent().path) { continue }   // no screensaver has run yet
            do { try FileManager.default.createDirectory(at: d, withIntermediateDirectories: true); try text.write(to: d.appendingPathComponent(name), atomically: true, encoding: .utf8) }
            catch { log("cannot write \(name) for \(d == support[0] ? "the app" : "the screensaver"): \(error.localizedDescription)") }   // macOS lets the user refuse the second one
        }
    }

    // The app downloads the .ics itself and hands the text to the page.
    func calendar() {
        guard let s = try? String(contentsOf: icalFile, encoding: .utf8) else { return }   // no file: no calendar
        guard let url = URL(string: s.trimmingCharacters(in: .whitespacesAndNewlines)), url.scheme == "https" else { calendarNote = " (not a valid link)"; log("ical.txt holds no https link"); return }
        if icsTask != nil { return }   // one at a time; a new link cancels the old download
        var task: URLSessionDataTask!
        task = URLSession.shared.dataTask(with: URLRequest(url: url, cachePolicy: .reloadIgnoringLocalAndRemoteCacheData, timeoutInterval: 30)) { data, resp, err in   // never a stored copy
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0, text = data.flatMap { String(data: $0, encoding: .utf8) }
            DispatchQueue.main.async {
                guard self.icsTask === task else { return }; self.icsTask = nil; defer { self.calTitle() }
                guard err == nil, code == 200, let text, text.contains("BEGIN:VCALENDAR") else {   // offline, or a wrong link: keep the last meetings and say so in the menu
                    self.calendarNote = code == 0 ? " (offline)" : code == 200 ? " (not a calendar)" : " (error \(code))"; log("calendar: code \(code) \((err as NSError?)?.code ?? 0)"); return }
                self.calendarNote = ""; self.icsAt = Date()
                if let old = self.ics, bare(text) == bare(old), Date().timeIntervalSince(self.icsSent) < 3600 { self.calInfo(); return }   // hourly anyway: the page keeps today and tomorrow
                self.ics = text; self.icsSent = Date(); self.share(text, "calendar.ics"); self.setScripts(); log("calendar: new text"); self.show(text)
            }
        }
        icsTask = task; task.resume()
    }
    // ---- the two notes on the board: ~/Clock/note-1.md and note-2.md. You or any program on this Mac may write them; looked at every 2 s
    var noteFiles: [URL] { [1, 2].map { icalFile.deletingLastPathComponent().appendingPathComponent("note-\($0).md") } }
    func readNotes(force: Bool = false) {
        guard UserDefaults.standard.bool(forKey: "notesMade") else { return }
        let stamp = noteFiles.map { f in ((try? FileManager.default.attributesOfItem(atPath: f.path)) ?? [:]).filter { [.modificationDate, .size, .systemFileNumber].contains($0.key) }.map { "\($0.key.rawValue)=\($0.value)" }.sorted().joined() }.joined(separator: "|")
        if stamp == noteStamp && !force { return }
        noteStamp = stamp
        let t = noteFiles.map { f -> String in guard let h = try? FileHandle(forReadingFrom: f) else { return "" }; defer { try? h.close() }; return String(decoding: (try? h.read(upToCount: 8000)) ?? Data(), as: UTF8.self) }   // no file: a blank note
        let js = "setNotes({Note_0:\(quoted(t[0])),Note_1:\(quoted(t[1]))})"
        if js != notesJS { notesJS = js; log("notes: read, \(t[0].count) and \(t[1].count) characters"); share(js, "notes.js"); setScripts(); webs.filter { ready.contains(ObjectIdentifier($0)) }.forEach { $0.evaluateJavaScript(js) { _, e in if let e { log("notes: \(e)") } } } }
    }
    func makeNotes(_ web: WKWebView) {   // the first time: the files, with what is on the board now
        web.evaluateJavaScript("[TODOS.Note_0, TODOS.Note_1]") { t, _ in
            guard let t = t as? [String], t.count == 2, !UserDefaults.standard.bool(forKey: "notesMade") else { return }
            do { try FileManager.default.createDirectory(at: self.noteFiles[0].deletingLastPathComponent(), withIntermediateDirectories: true)
                for (f, s) in zip(self.noteFiles, t) where !FileManager.default.fileExists(atPath: f.path) { try (s + "\n").write(to: f, atomically: true, encoding: .utf8) }
                UserDefaults.standard.set(true, forKey: "notesMade"); self.readNotes() } catch { log("notes: \(error.localizedDescription)") }
        }
    }
    @objc func editNotes() {
        let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.apple.TextEdit")!
        NSWorkspace.shared.open(noteFiles.filter { FileManager.default.fileExists(atPath: $0.path) }, withApplicationAt: app, configuration: NSWorkspace.OpenConfiguration())
    }

    func show(_ text: String) {
        webs.filter { ready.contains(ObjectIdentifier($0)) }.forEach { $0.evaluateJavaScript("setCalendarICS(\(quoted(text)))") { _, e in if let e { self.calendarNote = " (could not be read)"; log("calendar: \(e)"); self.calTitle() } else { self.calInfo() } } }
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
        let none = "BEGIN:VCALENDAR\nEND:VCALENDAR\n"; icsTask?.cancel(); icsTask = nil; icsAt = nil; icsInfo = ""; calendarNote = ""
        ics = none; icsSent = .distantPast; share(none, "calendar.ics"); show(none)   // the old meetings go at once
        if link.isEmpty { try? FileManager.default.removeItem(at: icalFile); setScripts(); return }
        try! FileManager.default.createDirectory(at: icalFile.deletingLastPathComponent(), withIntermediateDirectories: true)
        try! link.write(to: icalFile, atomically: true, encoding: .utf8)
        setScripts(); calendar()
    }

    // ---- Pomodoro
    func webView(_ web: WKWebView, didFinish nav: WKNavigation!) { ready.insert(ObjectIdentifier(web)); if let ics { show(ics) }; if UserDefaults.standard.bool(forKey: "notesMade") { if !notesJS.isEmpty { web.evaluateJavaScript(notesJS) } } else { makeNotes(web) }; web.evaluateJavaScript("setPomodoro(\(pomo?.js ?? "null"));" + motion); DispatchQueue.main.asyncAfter(deadline: .now() + 15) { [weak self] in self?.keepPicture() } }   // after every (re)load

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
        share(p.map { String(data: try! JSONEncoder().encode($0), encoding: .utf8)! } ?? "null", "pomodoro.json")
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

    func setMode(_ m: Mode) { mode = m; UserDefaults.standard.set(m.rawValue, forKey: "mode"); place() }

    @objc func toggleLogin(_ m: NSMenuItem) {
        do { if SMAppService.mainApp.status == .enabled { try SMAppService.mainApp.unregister() } else { try SMAppService.mainApp.register() } }
        catch { log("login item: \(error.localizedDescription)"); SMAppService.openSystemSettingsLoginItems() }   // e.g. switched off there: only the user can switch it on again
        m.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.mainMenu = mainMenu()
app.run()
