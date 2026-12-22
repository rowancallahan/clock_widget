// Loads the installed Clock Scene.saver the way System Settings does, runs it for 25 s in a window and saves what it draws.
// usage: swiftc try_saver.swift -o try -framework ScreenSaver -framework WebKit && ./try OUT.png
import ScreenSaver
import WebKit
let app = NSApplication.shared; app.setActivationPolicy(.accessory)
let b = Bundle(path: NSHomeDirectory() + "/Library/Screen Savers/Clock Scene.saver")!; precondition(b.load(), "the saver bundle does not load")
let cls = b.principalClass as! ScreenSaverView.Type, r = NSRect(x: 0, y: 0, width: 1440, height: 932)
let v = cls.init(frame: r, isPreview: false)!, w = NSWindow(contentRect: r, styleMask: .borderless, backing: .buffered, defer: false)
w.contentView = v; w.orderFrontRegardless(); v.startAnimation()
DispatchQueue.main.asyncAfter(deadline: .now() + 25) {
    let web = v.subviews.compactMap { $0 as? WKWebView }.first!
    web.evaluateJavaScript("window.__live && window.__live.sectorBuilds") { n, err in
        precondition(err == nil && (n as? Int ?? 0) > 0, "the clock did not draw: \(String(describing: n)) \(String(describing: err))")
        web.takeSnapshot(with: nil) { im, err in
            precondition(err == nil, "\(err!)"); let rep = NSBitmapImageRep(data: im!.tiffRepresentation!)!
            try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: CommandLine.arguments[1])); print("SAVER_OK builds", n!); exit(0)
        }
    }
}
app.run()
