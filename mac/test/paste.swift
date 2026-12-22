// Cmd-V in a text field of a menu-bar app with our main menu, in an alert like "Calendar link...". Overwrites the clipboard: for the GitHub Mac only.
// swiftc needs this file as main.swift, next to Mode.swift
import Cocoa
let app = NSApplication.shared; app.setActivationPolicy(.accessory)
if CommandLine.arguments.count == 1 { app.mainMenu = mainMenu() }   // any argument: without the menu (the bug)
let text = "https://example.com/basic.ics"; NSPasteboard.general.clearContents(); NSPasteboard.general.setString(text, forType: .string)
let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 420, height: 24)), a = NSAlert(); a.accessoryView = field; a.addButton(withTitle: "Save"); a.window.initialFirstResponder = field
let t = Timer(timeInterval: 2, repeats: false) { _ in
    let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: .command, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: a.window.windowNumber, context: nil,
                             characters: "v", charactersIgnoringModifiers: "v", isARepeat: false, keyCode: 9)!
    app.sendEvent(e); print(field.stringValue == text ? "PASTE_OK" : "PASTE_FAILED '\(field.stringValue)'"); exit(field.stringValue == text ? 0 : 1)
}
RunLoop.main.add(t, forMode: .modalPanel); app.activate(ignoringOtherApps: true); _ = a.runModal()
