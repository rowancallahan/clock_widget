// Window spec per display mode (pure: no AppKit state; asserted by test_mode.swift).
//   desktop:    the wallpaper. Borderless, at the desktop-window level (icons stay on top), clicks go through, on every Space.
//   fullscreen: a normal-level borderless window over the whole screen (menu bar and Dock hidden while it is front); Esc goes back to desktop.
import Cocoa

enum Mode: String, CaseIterable { case desktop, fullscreen
    var title: String { self == .desktop ? "Desktop" : "Full screen" }
}

struct WindowSpec: Equatable { let level: NSWindow.Level; let frame: NSRect; let ignoresMouse: Bool; let behavior: NSWindow.CollectionBehavior }

func spec(_ m: Mode, screen: NSRect) -> WindowSpec {
    switch m {
    case .desktop: return WindowSpec(level: NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow))), frame: screen, ignoresMouse: true,
                                     behavior: [.canJoinAllSpaces, .stationary, .ignoresCycle])
    case .fullscreen: return WindowSpec(level: .normal, frame: screen, ignoresMouse: false, behavior: [.moveToActiveSpace])
    }
}

// The main menu. A menu-bar app shows none, but without an Edit menu Cmd-V, C, X, A do nothing in its text fields (the calendar link).
func mainMenu() -> NSMenu {
    let edit = NSMenu(title: "Edit"), top = NSMenu(), it = NSMenuItem(title: "Edit", action: nil, keyEquivalent: "")
    for (t, a, k) in [("Cut", #selector(NSText.cut(_:)), "x"), ("Copy", #selector(NSText.copy(_:)), "c"), ("Paste", #selector(NSText.paste(_:)), "v"), ("Select All", #selector(NSText.selectAll(_:)), "a")] {
        edit.addItem(NSMenuItem(title: t, action: a, keyEquivalent: k))
    }
    top.addItem(it); it.submenu = edit; return top
}
