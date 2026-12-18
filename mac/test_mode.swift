// swiftc Mode.swift test_mode.swift -o /tmp/test_mode && /tmp/test_mode   (mac/build.sh runs it before building the app)
import Cocoa
let s = NSRect(x: 0, y: 0, width: 1470, height: 956)   // a 15" MacBook Air screen in points
let d = spec(.desktop, screen: s), f = spec(.fullscreen, screen: s)
precondition(d.level.rawValue == Int(CGWindowLevelForKey(.desktopWindow)) && d.level < .normal, "desktop: wallpaper level, below normal windows")
precondition(d.frame == s && d.ignoresMouse && d.behavior.contains(.canJoinAllSpaces) && d.behavior.contains(.stationary), "desktop: whole screen, click-through, every Space")
precondition(f.level == .normal && f.frame == s && !f.ignoresMouse, "full screen: normal level, whole screen, takes keys and clicks (Esc)")
precondition(Mode(rawValue: "desktop") == .desktop && Mode(rawValue: "fullscreen") == .fullscreen && Mode.allCases.count == 2, "modes")
print("mode specs ok")
