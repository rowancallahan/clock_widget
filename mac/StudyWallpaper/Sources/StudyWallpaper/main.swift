// StudyWallpaper: the live study player as the desktop wallpaper. Background app (LSUIElement), menu-bar control.
// No error handling on purpose: a missing resource or failed call crashes at once (preconditions, try!, !).
import Cocoa
import WebKit
import IOKit.ps
import ServiceManagement

let defaults = UserDefaults.standard
let home = FileManager.default.homeDirectoryForCurrentUser
let webDir = Bundle.main.resourceURL!.appendingPathComponent("web")
let indexURL = webDir.appendingPathComponent("index.html")

// Page-side hooks, injected before the page runs.
// rAF gate: while paused, animation callbacks are held (the page's loop stops, the GPU/CPU go idle).
// ical: ~/Clock/ical.txt is passed as window.STUDY_ICAL and as localStorage "ical" (what web/src/ical.js reads).
func hooks(ical: String?) -> WKUserScript {
    var js = """
    (()=>{const raf=window.requestAnimationFrame.bind(window);let held=[];window.__paused=false;
    window.requestAnimationFrame=cb=>raf(t=>window.__paused?held.push(cb):cb(t));
    window.__setPaused=p=>{window.__paused=p;if(!p){const h=held;held=[];h.forEach(cb=>raf(cb))}};})();
    """
    if let ical { js += "window.STUDY_ICAL=\(jsString(ical));localStorage.setItem('ical',window.STUDY_ICAL);" }
    return WKUserScript(source: js, injectionTime: .atDocumentStart, forMainFrameOnly: true)
}
func jsString(_ s: String) -> String {
    let d = try! JSONSerialization.data(withJSONObject: [s]); let a = String(data: d, encoding: .utf8)!
    return String(a.dropFirst().dropLast())
}
// Wallpaper only: hide the test controls, fill the screen with the canvas (aspect-fill, crops the overflow).
let fillCSS = WKUserScript(source: """
(()=>{const st=document.createElement('style');st.textContent='html,body{margin:0;overflow:hidden;background:#000}#bar{display:none!important}#wrap{max-width:none!important;margin:0!important}canvas{position:fixed;inset:0;width:100vw!important;height:100vh!important;object-fit:cover}';
document.head.appendChild(st);})();
""", injectionTime: .atDocumentEnd, forMainFrameOnly: true)

final class App: NSObject, NSApplicationDelegate {
    var windows: [NSWindow] = [], webs: [WKWebView] = []
    var notes: NSWindow?, notesWeb: WKWebView?
    var item: NSStatusItem!
    var locked = false, displayAsleep = false, onBattery = false
    var mode: String { get { defaults.string(forKey: "mode") ?? "desk" } set { defaults.set(newValue, forKey: "mode") } }
    var cap: Int { get { defaults.object(forKey: "cap") as? Int ?? 60 } set { defaults.set(newValue, forKey: "cap") } }
    var pauseOnBattery: Bool { get { defaults.object(forKey: "pauseOnBattery") as? Bool ?? true } set { defaults.set(newValue, forKey: "pauseOnBattery") } }
    var effectiveMode: String { pauseOnBattery && onBattery ? "basic" : mode }

    // Same data store for every web view, so notes written in the editor window are the ones the wallpaper reads.
    func config(wallpaper: Bool) -> WKWebViewConfiguration {
        let c = WKWebViewConfiguration()
        c.websiteDataStore = .default()
        c.preferences.setValue(true, forKey: "allowFileAccessFromFileURLs")   // the player fetch()es sprites/meta.json from file://
        let icalFile = home.appendingPathComponent("Clock/ical.txt")
        let ical = FileManager.default.fileExists(atPath: icalFile.path) ? try! String(contentsOf: icalFile, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines) : nil
        c.userContentController.addUserScript(hooks(ical: ical))
        if wallpaper {
            c.userContentController.addUserScript(fillCSS)
            // Mode/cap are set through the page's own <select>s once its init has attached the handlers.
            c.userContentController.addUserScript(WKUserScript(source: """
            window.__apply=(m,c)=>{const s=(id,v)=>{const e=document.getElementById(id);if(e){e.value=v;e.dispatchEvent(new Event('change'))}};s('mode',m);s('cap',c)};
            (()=>{const t=setInterval(()=>{const e=document.getElementById('mode');if(!e||e.onchange){clearInterval(t);window.__apply('\(effectiveMode)',\(cap))}},200)})();
            """, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        }
        return c
    }

    func applicationDidFinishLaunching(_ n: Notification) {
        precondition(FileManager.default.fileExists(atPath: indexURL.path), "missing bundled web/index.html at \(indexURL.path)")
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button!.title = "🕰"
        onBattery = Self.readBattery()
        rebuildMenu()
        build()
        let nc = NotificationCenter.default, ws = NSWorkspace.shared.notificationCenter, dc = DistributedNotificationCenter.default()
        nc.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.build() }
        nc.addObserver(forName: NSWindow.didChangeOcclusionStateNotification, object: nil, queue: .main) { [weak self] _ in self?.updatePause() }
        ws.addObserver(forName: NSWorkspace.screensDidSleepNotification, object: nil, queue: .main) { [weak self] _ in self?.displayAsleep = true; self?.updatePause() }
        ws.addObserver(forName: NSWorkspace.screensDidWakeNotification, object: nil, queue: .main) { [weak self] _ in self?.displayAsleep = false; self?.updatePause() }
        dc.addObserver(forName: .init("com.apple.screenIsLocked"), object: nil, queue: .main) { [weak self] _ in self?.locked = true; self?.updatePause() }
        dc.addObserver(forName: .init("com.apple.screenIsUnlocked"), object: nil, queue: .main) { [weak self] _ in self?.locked = false; self?.updatePause() }
        Timer.scheduledTimer(withTimeInterval: 30, repeats: true) { [weak self] _ in
            guard let s = self, s.onBattery != Self.readBattery() else { return }
            s.onBattery.toggle(); s.applySettings()
        }
    }

    static func readBattery() -> Bool {
        let info = IOPSCopyPowerSourcesInfo().takeRetainedValue()
        return IOPSGetProvidingPowerSourceType(info).takeUnretainedValue() as String == kIOPSBatteryPowerValue
    }

    func build() {
        windows.forEach { $0.close() }; windows = []; webs = []
        for screen in NSScreen.screens {
            let w = NSWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
            w.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)))
            w.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
            w.ignoresMouseEvents = true
            w.isReleasedWhenClosed = false
            w.backgroundColor = .black
            let web = WKWebView(frame: w.contentView!.bounds, configuration: config(wallpaper: true))
            web.autoresizingMask = [.width, .height]
            web.loadFileURL(indexURL, allowingReadAccessTo: webDir)
            w.contentView!.addSubview(web)
            w.setFrame(screen.frame, display: true)
            w.orderBack(nil)
            windows.append(w); webs.append(web)
        }
        assert(!windows.isEmpty)
        updatePause()
    }

    func updatePause() {
        for (w, web) in zip(windows, webs) {
            let paused = locked || displayAsleep || !w.occlusionState.contains(.visible)
            web.evaluateJavaScript("window.__setPaused&&window.__setPaused(\(paused))")
        }
    }
    func applySettings() {
        webs.forEach { $0.evaluateJavaScript("window.__apply&&window.__apply('\(effectiveMode)',\(cap))") }
        rebuildMenu()
    }

    // ---- menu
    func rebuildMenu() {
        let menu = NSMenu()
        func add(_ title: String, _ sel: Selector, on: Bool = false, to m: NSMenu, obj: Any? = nil) {
            let i = NSMenuItem(title: title, action: sel, keyEquivalent: ""); i.target = self; i.state = on ? .on : .off; i.representedObject = obj; m.addItem(i)
        }
        add("Edit notes…", #selector(editNotes), to: menu)
        let modeItem = NSMenuItem(title: "Mode", action: nil, keyEquivalent: ""), modeMenu = NSMenu()
        for m in ["desk", "basic"] { add(m, #selector(pickMode(_:)), on: mode == m, to: modeMenu, obj: m) }
        modeItem.submenu = modeMenu; menu.addItem(modeItem)
        let capItem = NSMenuItem(title: "FPS cap", action: nil, keyEquivalent: ""), capMenu = NSMenu()
        for c in [30, 60, 120] { add("\(c)", #selector(pickCap(_:)), on: cap == c, to: capMenu, obj: c) }
        capItem.submenu = capMenu; menu.addItem(capItem)
        add("Pause on battery (basic mode)", #selector(toggleBattery), on: pauseOnBattery, to: menu)
        add("Start at login", #selector(toggleLogin), on: SMAppService.mainApp.status == .enabled, to: menu)
        menu.addItem(.separator())
        menu.addItem(NSMenuItem(title: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"))
        item.menu = menu
    }
    @objc func pickMode(_ s: NSMenuItem) { mode = s.representedObject as! String; applySettings() }
    @objc func pickCap(_ s: NSMenuItem) { cap = s.representedObject as! Int; applySettings() }
    @objc func toggleBattery() { pauseOnBattery.toggle(); applySettings() }
    @objc func toggleLogin() {
        if SMAppService.mainApp.status == .enabled { try! SMAppService.mainApp.unregister() } else { try! SMAppService.mainApp.register() }
        rebuildMenu()
    }
    @objc func editNotes() {
        if notes == nil {
            let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1100, height: 760), styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
            w.title = "Study notes"; w.isReleasedWhenClosed = false; w.center()
            let web = WKWebView(frame: w.contentView!.bounds, configuration: config(wallpaper: false))
            web.autoresizingMask = [.width, .height]
            web.loadFileURL(indexURL, allowingReadAccessTo: webDir)
            w.contentView!.addSubview(web)
            // On close, reload the wallpapers so they pick up whatever was saved to the shared localStorage.
            NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: w, queue: .main) { [weak self] _ in
                self?.webs.forEach { $0.reload() }; self?.notes = nil
            }
            notes = w; notesWeb = web
        }
        NSApp.activate(ignoringOtherApps: true)
        notes!.makeKeyAndOrderFront(nil)
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
