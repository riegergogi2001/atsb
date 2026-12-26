// swift-tools-version: 6.0
// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// The window of ATSB VSC: what the service says and takes (VSCControl), and the app that shows it (ATSBVSC). No packages of others.
import PackageDescription

let package = Package(
    name: "ATSBVSC",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "VSCControl", path: "src/Control"),
        .executableTarget(name: "ATSBVSC", dependencies: ["VSCControl"], path: "src/App"),
        .testTarget(name: "VSCTests", dependencies: ["VSCControl", "ATSBVSC"], path: "tests", exclude: ["fake_service.py"]),
    ]
)
