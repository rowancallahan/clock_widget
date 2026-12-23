// Clock Scene screensaver: the same web build as Clock Scene.app, read straight from this bundle in a WKWebView.
// The app leaves its last calendar and the running Pomodoro in <home>/Library/Application Support/Clock, where <home> is this process's
// NSHomeDirectory(): under legacyScreenSaver's sandbox that is its own container, and the app writes there too.
// The saver never touches the network: a content rule list blocks every non-file URL.
import ScreenSaver
import WebKit

@objc(ClockSceneSaverView)
final class ClockSceneSaverView: ScreenSaverView, WKNavigationDelegate {
    let web = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
    let shared = URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("Library/Application Support/Clock")
    var loaded = false

    override init?(frame: NSRect, isPreview: Bool) {
        super.init(frame: frame, isPreview: isPreview)
        wantsLayer = true; layer?.backgroundColor = .black
        web.frame = bounds; web.autoresizingMask = [.width, .height]; web.navigationDelegate = self
        web.setValue(false, forKey: "drawsBackground")   // no white before the first picture
        if web.responds(to: Selector(("_setWindowOcclusionDetectionEnabled:"))) { web.setValue(false, forKey: "windowOcclusionDetectionEnabled") }   // macOS 14+ takes a saver's window for covered and stops the page
        addSubview(web)
        web.configuration.userContentController.addUserScript(WKUserScript(source: "window.CALENDAR_OVERRIDE=[]", injectionTime: .atDocumentStart, forMainFrameOnly: true))   // never the sample events
        let dir = Bundle(for: ClockSceneSaverView.self).url(forResource: "web", withExtension: nil)!
        let rules = #"[{"trigger":{"url-filter":".*"},"action":{"type":"block"}},{"trigger":{"url-filter":"^file:"},"action":{"type":"ignore-previous-rules"}}]"#
        WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "clock-file-only", encodedContentRuleList: rules) { list, err in
            if let list { self.web.configuration.userContentController.add(list) } else { NSLog("Clock Scene: content rules: %@", "\(String(describing: err))") }
            self.web.loadFileURL(dir.appendingPathComponent("index.html"), allowingReadAccessTo: dir)
        }
        // since macOS 14 the host may go on running a dismissed saver: end it, as other savers do
        if !isPreview { DistributedNotificationCenter.default().addObserver(forName: .init("com.apple.screensaver.willstop"), object: nil, queue: .main) { [weak self] _ in
            self?.web.removeFromSuperview(); DispatchQueue.main.asyncAfter(deadline: .now() + 2) { exit(0) } } }
    }
    required init?(coder: NSCoder) { fatalError("ClockSceneSaverView: no coder") }

    func push() {   // what the app last left here (it need not be running). No file: nothing
        if let t = try? String(contentsOf: shared.appendingPathComponent("calendar.ics"), encoding: .utf8) {
            web.evaluateJavaScript("setCalendarICS(\(String(data: try! JSONSerialization.data(withJSONObject: [t]), encoding: .utf8)!.dropFirst().dropLast()))") { _, e in if let e { NSLog("Clock Scene: calendar: %@", "\(e)") } } }
        if let p = try? String(contentsOf: shared.appendingPathComponent("pomodoro.json"), encoding: .utf8) { web.evaluateJavaScript("setPomodoro(\(p))") }
        if let n = try? String(contentsOf: shared.appendingPathComponent("notes.js"), encoding: .utf8) { web.evaluateJavaScript(n) }
        if let r = try? String(contentsOf: shared.appendingPathComponent("rich"), encoding: .utf8), r == "false" { web.evaluateJavaScript("setSwing(false);setAlive(false)") }   // Light, as chosen in the app
    }

    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { DispatchQueue.main.asyncAfter(deadline: .now() + 2) { w.reload() } }
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { loaded = true; push() }
    override func startAnimation() { super.startAnimation(); web.isHidden = false; if loaded { push() } }   // hidden: the page stops its timer
    override func stopAnimation() { super.stopAnimation(); web.isHidden = true }
    override func animateOneFrame() {}
    override var hasConfigureSheet: Bool { false }
    override var configureSheet: NSWindow? { nil }
}
