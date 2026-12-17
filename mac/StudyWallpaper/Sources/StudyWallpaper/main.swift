// StudyWallpaper: the live study-clock player as the desktop wallpaper, one WKWebView window per screen.
// Menu-bar only (LSUIElement). Renders nothing while the screen is locked, displays sleep, or the desktop is covered.
// Web folder: Contents/Resources/web/index.html (+ sprites/). Calendar: ~/Clock/ical.txt (URL only, never committed).
import Cocoa
import WebKit
import ServiceManagement

let loginLabel = "local.study.wallpaper"
let icalFile = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Clock/ical.txt")

// Page-side glue. The wallpaper hides the player's control bar and aspect-fills the canvas (object-fit: cover),
// and rAF is wrapped so the app can freeze rendering without the page's cooperation.
let wallpaperCSS = "html,body{margin:0;height:100%;overflow:hidden;background:#1b140e}#bar{display:none!important}#wrap{position:fixed;inset:0;max-width:none!important}canvas{width:100%!important;height:100%!important;object-fit:cover}"
let rafGate = """
(() => { const raf = window.requestAnimationFrame.bind(window); let held = [];
  window.__paused = false;
  window.requestAnimationFrame = f => window.__paused ? (held.push(f), 0) : raf(f);
  window.__setPaused = p => { window.__paused = p; if (!p) { const h = held; held = []; h.forEach(f => raf(f)); } };
})();
"""

final class App: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    var windows: [NSWindow] = [], webs: [WKWebView] = []
    var notesWindow: NSWindow?
    var loaded = Set<ObjectIdentifier>()   // pages whose document-start script (window.__setPaused) exists
    var item: NSStatusItem!
    let power = PowerState()
    let web = Bundle.main.resourceURL!.appendingPathComponent("web")
    let defaults = UserDefaults.standard
    var mode: String { get { defaults.string(forKey: "mode") ?? "desk" } set { defaults.set(newValue, forKey: "mode") } }
    var cap: Int { get { defaults.object(forKey: "cap") as? Int ?? 60 } set { defaults.set(newValue, forKey: "cap") } }
    var pauseOnBattery: Bool { get { defaults.bool(forKey: "pauseOnBattery") } set { defaults.set(newValue, forKey: "pauseOnBattery") } }
    var menu = NSMenu()

    func applicationDidFinishLaunching(_ n: Notification) {
        precondition(FileManager.default.fileExists(atPath: web.appendingPathComponent("index.html").path), "web/index.html missing from the app bundle")
        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button!.title = "🕰"
        item.menu = menu
        menu.delegate = self
        buildScreens()
        NotificationCenter.default.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.buildScreens() }
        NotificationCenter.default.addObserver(forName: NSWindow.didChangeOcclusionStateNotification, object: nil, queue: .main) { [weak self] _ in self?.apply() }
        power.onChange = { [weak self] in self?.apply() }
    }

    // ---- windows
    func pageURL(_ fragment: String?) -> URL { var c = URLComponents(url: web.appendingPathComponent("index.html"), resolvingAgainstBaseURL: false)!; c.fragment = fragment; return c.url! }

    func config(wallpaper: Bool) -> WKWebViewConfiguration {
        let cfg = WKWebViewConfiguration()   // default data store: the wallpaper and the notes window share localStorage
        let u = cfg.userContentController
        u.addUserScript(WKUserScript(source: rafGate, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        if let s = try? String(contentsOf: icalFile, encoding: .utf8) {   // no file: no calendar
            let link = s.trimmingCharacters(in: .whitespacesAndNewlines)
            precondition(link.hasPrefix("https://"), "~/Clock/ical.txt must hold one https:// calendar address")
            let js = String(data: try! JSONSerialization.data(withJSONObject: [link]), encoding: .utf8)!.dropFirst().dropLast()
            u.addUserScript(WKUserScript(source: "window.ICAL_URL=\(js)", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        if wallpaper {
            let css = "const s=document.createElement('style');s.textContent='\(wallpaperCSS)';document.head.appendChild(s)"
            u.addUserScript(WKUserScript(source: css, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        }
        return cfg
    }

    func buildScreens() {
        windows.forEach { $0.close() }; windows = []; webs = []; loaded = []
        for screen in NSScreen.screens {
            let w = NSWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
            w.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)))
            w.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
            w.ignoresMouseEvents = true
            w.isReleasedWhenClosed = false
            w.backgroundColor = NSColor(srgbRed: 0.106, green: 0.078, blue: 0.055, alpha: 1)
            let v = WKWebView(frame: w.contentView!.bounds, configuration: config(wallpaper: true))
            v.autoresizingMask = [.width, .height]
            v.navigationDelegate = self
            w.contentView!.addSubview(v)
            w.setFrame(screen.frame, display: true)
            w.orderBack(nil)
            v.loadFileURL(pageURL(nil), allowingReadAccessTo: web)
            windows.append(w); webs.append(v)
        }
    }

    func webView(_ w: WKWebView, didFinish _: WKNavigation!) { loaded.insert(ObjectIdentifier(w)); apply() }

    // ---- power policy
    var effectiveMode: String { power.onBattery ? "basic" : mode }
    var shouldPause: Bool {
        let covered = !windows.isEmpty && windows.allSatisfy { !$0.occlusionState.contains(.visible) }
        return power.locked || power.displaysAsleep || power.systemAsleep || covered || (power.onBattery && pauseOnBattery)
    }
    func apply() {
        let js = """
        (() => { const m = document.getElementById('mode'), c = document.getElementById('cap');
          if (m && m.value !== '\(effectiveMode)') { m.value = '\(effectiveMode)'; m.dispatchEvent(new Event('change')); }
          if (c && '\(effectiveMode)' === 'desk') c.value = '\(cap)';
          window.__setPaused(\(shouldPause)); })()
        """
        for v in webs where loaded.contains(ObjectIdentifier(v)) { v.evaluateJavaScript(js) { _, err in precondition(err == nil, "apply() failed: \(String(describing: err))") } }
    }

    // ---- notes window (normal window, same data store)
    @objc func editNotes() {
        if notesWindow == nil {
            let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 960, height: 640), styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
            w.title = "Study notes"; w.isReleasedWhenClosed = false; w.center()
            let v = WKWebView(frame: w.contentView!.bounds, configuration: config(wallpaper: false))
            v.autoresizingMask = [.width, .height]
            w.contentView!.addSubview(v)
            v.loadFileURL(pageURL("notes"), allowingReadAccessTo: web)
            notesWindow = w
        }
        NSApp.activate(ignoringOtherApps: true)
        notesWindow!.makeKeyAndOrderFront(nil)
    }

    // ---- menu actions
    @objc func setMode(_ m: NSMenuItem) { mode = m.representedObject as! String; apply() }
    @objc func setCap(_ m: NSMenuItem) { cap = m.representedObject as! Int; apply() }
    @objc func togglePauseOnBattery() { pauseOnBattery.toggle(); apply() }
    @objc func toggleLogin() {
        if SMAppService.mainApp.status == .enabled { try! SMAppService.mainApp.unregister(); removeLaunchAgent() }
        else {
            do { try SMAppService.mainApp.register() }
            catch { print("SMAppService failed (\(error)); installing a LaunchAgent instead"); installLaunchAgent() }
        }
    }
    var agent: URL { FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/LaunchAgents/\(loginLabel).plist") }
    func installLaunchAgent() {
        let plist: [String: Any] = ["Label": loginLabel, "ProgramArguments": [Bundle.main.executablePath!], "RunAtLoad": true, "ProcessType": "Interactive"]
        let data = try! PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0)
        try! FileManager.default.createDirectory(at: agent.deletingLastPathComponent(), withIntermediateDirectories: true)
        try! data.write(to: agent)
    }
    func removeLaunchAgent() { if FileManager.default.fileExists(atPath: agent.path) { try! FileManager.default.removeItem(at: agent) } }
}

extension App: NSMenuDelegate {
    func menuNeedsUpdate(_ menu: NSMenu) {   // rebuilt on open so checkmarks and the battery state are current
        menu.removeAllItems()
        func add(_ t: String, _ a: Selector?, _ rep: Any? = nil, on: Bool = false, key: String = "") {
            let i = NSMenuItem(title: t, action: a, keyEquivalent: key); i.target = self; i.representedObject = rep; i.state = on ? .on : .off; menu.addItem(i)
        }
        add("Edit notes…", #selector(editNotes), key: "e")
        menu.addItem(.separator())
        for m in ["desk", "basic"] { add("Mode: \(m)", #selector(setMode(_:)), m, on: mode == m) }
        if power.onBattery { add("On battery: forcing basic", nil) }
        menu.addItem(.separator())
        for c in [30, 60, 120] { add("FPS cap \(c)", #selector(setCap(_:)), c, on: cap == c) }
        menu.addItem(.separator())
        add("Pause on battery", #selector(togglePauseOnBattery), on: pauseOnBattery)
        add("Start at login", #selector(toggleLogin), on: SMAppService.mainApp.status == .enabled || FileManager.default.fileExists(atPath: agent.path))
        menu.addItem(.separator())
        let q = NSMenuItem(title: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q"); q.target = NSApp; menu.addItem(q)
    }
}

let app = NSApplication.shared
let delegate = App()
app.delegate = delegate
app.setActivationPolicy(.accessory)
app.run()
