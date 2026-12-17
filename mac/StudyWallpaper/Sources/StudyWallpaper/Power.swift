// Power state: battery, screen lock, display sleep, system sleep. Reports "should we render?" changes to one callback.
import Cocoa
import IOKit.ps

final class PowerState {
    private(set) var onBattery = false
    private(set) var locked = false
    private(set) var displaysAsleep = false
    private(set) var systemAsleep = false
    var onChange: (() -> Void)?

    init() {
        onBattery = Self.readBattery()
        let ws = NSWorkspace.shared.notificationCenter
        let dc = DistributedNotificationCenter.default()
        func watch(_ c: NotificationCenter, _ n: Notification.Name, _ f: @escaping (PowerState) -> Void) {
            c.addObserver(forName: n, object: nil, queue: .main) { [unowned self] _ in f(self); self.onChange?() }
        }
        watch(ws, NSWorkspace.screensDidSleepNotification) { $0.displaysAsleep = true }
        watch(ws, NSWorkspace.screensDidWakeNotification) { $0.displaysAsleep = false }
        watch(ws, NSWorkspace.willSleepNotification) { $0.systemAsleep = true }
        watch(ws, NSWorkspace.didWakeNotification) { $0.systemAsleep = false }
        watch(ws, NSWorkspace.sessionDidResignActiveNotification) { $0.locked = true }   // fast user switch
        watch(ws, NSWorkspace.sessionDidBecomeActiveNotification) { $0.locked = false }
        watch(dc, Notification.Name("com.apple.screenIsLocked")) { $0.locked = true }
        watch(dc, Notification.Name("com.apple.screenIsUnlocked")) { $0.locked = false }
        // IOKit power-source change callback (plug / unplug); C callback, so the context pointer carries self
        let ctx = Unmanaged.passUnretained(self).toOpaque()
        let src = IOPSNotificationCreateRunLoopSource({ p in
            let s = Unmanaged<PowerState>.fromOpaque(p!).takeUnretainedValue()
            s.onBattery = PowerState.readBattery(); s.onChange?()
        }, ctx)
        precondition(src != nil, "IOPSNotificationCreateRunLoopSource failed")
        CFRunLoopAddSource(CFRunLoopGetMain(), src!.takeRetainedValue(), .defaultMode)
    }

    static func readBattery() -> Bool {
        let info = IOPSCopyPowerSourcesInfo().takeRetainedValue()
        return IOPSGetProvidingPowerSourceType(info).takeUnretainedValue() as String == kIOPSBatteryPowerValue
    }
}
