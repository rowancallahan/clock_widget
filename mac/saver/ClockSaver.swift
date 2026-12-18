// Clock screensaver: the same web build as Clock.app (Resources/web) in a WKWebView. NOT COMPILER-CHECKED (written on Linux).
// The bundle is read-only, so web/ is copied once (per install) to <home>/Library/Application Support/Clock/saver-web, where
// calendar.js / todos.js can be replaced. <home> is NSHomeDirectory(): under legacyScreenSaver's sandbox that is
// ~/Library/Containers/com.apple.ScreenSaver.Engine.legacyScreenSaver/Data, so Clock.app writes calendar.ics (+ todos.js) there too.
// The saver never touches the network: a content rule list blocks every non-file URL, and the calendar is the app's last download.
import ScreenSaver
import WebKit

@objc(ClockSaverView)
final class ClockSaverView: ScreenSaverView, WKNavigationDelegate {
    let web = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
    let shared = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("Library/Application Support/Clock")
    var loaded = false

    override init?(frame: NSRect, isPreview: Bool) {
        super.init(frame: frame, isPreview: isPreview)
        web.frame = bounds
        web.autoresizingMask = [.width, .height]
        web.navigationDelegate = self
        addSubview(web)
        let dir = writableWeb()
        let rules = #"[{"trigger":{"url-filter":".*"},"action":{"type":"block"}},{"trigger":{"url-filter":"^file:"},"action":{"type":"ignore-previous-rules"}}]"#
        WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "clock-file-only", encodedContentRuleList: rules) { list, err in
            precondition(err == nil, "content rules: \(err!)")
            self.web.configuration.userContentController.add(list!)
            self.web.loadFileURL(dir.appendingPathComponent("index.html"), allowingReadAccessTo: dir)
        }
    }
    required init?(coder: NSCoder) { fatalError("ClockSaverView: no coder") }

    // Copy the bundle's web/ when it changed (stamp = its index.html mtime), then drop in the app's files.
    func writableWeb() -> URL {
        let fm = FileManager.default
        let src = Bundle(for: ClockSaverView.self).url(forResource: "web", withExtension: nil)!
        let dst = shared.appendingPathComponent("saver-web"), stamp = shared.appendingPathComponent("saver-web.stamp")
        let want = "\(try! fm.attributesOfItem(atPath: src.appendingPathComponent("index.html").path)[.modificationDate]!)"
        if (try? String(contentsOf: stamp, encoding: .utf8)) != want {
            if fm.fileExists(atPath: dst.path) { try! fm.removeItem(at: dst) }
            try! fm.createDirectory(at: shared, withIntermediateDirectories: true)
            try! fm.copyItem(at: src, to: dst)
            try! want.write(to: stamp, atomically: true, encoding: .utf8)
        }
        // never show the sample events: the real ones come from calendar.ics after load
        try! "window.CALENDAR=[];\n".write(to: dst.appendingPathComponent("calendar.js"), atomically: true, encoding: .utf8)
        let todos = shared.appendingPathComponent("todos.js")
        if fm.fileExists(atPath: todos.path) {
            try! fm.removeItem(at: dst.appendingPathComponent("todos.js"))
            try! fm.copyItem(at: todos, to: dst.appendingPathComponent("todos.js"))
        }
        return dst
    }

    // The app's last-written .ics (works while the app is not running). No file: no events.
    func pushCalendar() {
        let ics = shared.appendingPathComponent("calendar.ics")
        guard FileManager.default.fileExists(atPath: ics.path) else { return }
        let text = try! String(contentsOf: ics, encoding: .utf8)
        let arg = String(data: try! JSONSerialization.data(withJSONObject: [text]), encoding: .utf8)!.dropFirst().dropLast()
        web.evaluateJavaScript("setCalendarICS(\(arg))") { _, err in precondition(err == nil, "setCalendarICS: \(err!)") }
    }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { loaded = true; pushCalendar() }

    // The page runs its own timer; hiding the view gives it visibilitychange (hidden) and it stops.
    override func startAnimation() { super.startAnimation(); web.isHidden = false; if loaded { pushCalendar() } }
    override func stopAnimation() { super.stopAnimation(); web.isHidden = true }
    override func animateOneFrame() {}
    override var hasConfigureSheet: Bool { false }
    override var configureSheet: NSWindow? { nil }
}
