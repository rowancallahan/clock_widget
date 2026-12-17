// swift-tools-version:5.9
import PackageDescription
let package = Package(
    name: "StudyWallpaper",
    platforms: [.macOS(.v13)],
    targets: [.executableTarget(name: "StudyWallpaper", path: "Sources/StudyWallpaper")]
)
