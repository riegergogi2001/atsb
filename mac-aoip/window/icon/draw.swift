// Copyright (c) 2026 Rieger Gergő and the ATSB contributors
// Draws the icon of ATSB VSC into an .iconset folder: a network socket seen from the front, with its two lamps for the two networks.
// Drawn while the app is built, so that no picture has to be kept.
//   swift draw.swift FOLDER.iconset
import AppKit

func colour(_ hex: Int) -> CGColor {
    CGColor(srgbRed: Double(hex >> 16 & 255) / 255, green: Double(hex >> 8 & 255) / 255, blue: Double(hex & 255) / 255, alpha: 1)
}

/// The icon with sides of `size` pixels; the numbers in it are those of Apple's grid of 1024.
func icon(_ size: Int) -> CGImage {
    let c = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                      bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.scaleBy(x: CGFloat(size) / 1024, y: CGFloat(size) / 1024)
    func fill(_ r: CGRect, corner: CGFloat = 0, _ hex: Int) {
        c.setFillColor(colour(hex))
        c.addPath(CGPath(roundedRect: r, cornerWidth: corner, cornerHeight: corner, transform: nil))
        c.fillPath()
    }
    fill(CGRect(x: 100, y: 100, width: 824, height: 824), corner: 186, 0xe9e4d8)
    fill(CGRect(x: 212, y: 812, width: 120, height: 44), corner: 8, 0x3fae5a)
    fill(CGRect(x: 692, y: 812, width: 120, height: 44), corner: 8, 0xf2a33a)

    // The opening, with the steps for the latch of the plug below. The line around it rounds its corners.
    let socket = CGMutablePath()
    socket.addLines(between: [(222, 780), (802, 780), (802, 345), (692, 345), (692, 262), (612, 262), (612, 190), (412, 190), (412, 262), (332, 262), (332, 345), (222, 345)]
        .map { CGPoint(x: $0.0, y: $0.1) })
    socket.closeSubpath()
    c.setFillColor(colour(0x1b1d21))
    c.setStrokeColor(colour(0x1b1d21))
    c.setLineWidth(32)
    c.setLineJoin(.round)
    c.addPath(socket)
    c.drawPath(using: .fillStroke)
    for i in 0..<8 { fill(CGRect(x: 260 + Double(i) * 66.6, y: 628, width: 38, height: 152), 0xe8b64c) }

    // Under 32 pixels letters are only noise.
    if size >= 32 {
        let name = NSAttributedString(string: "VSC", attributes: [.font: NSFont(name: "DINAlternate-Bold", size: 282)!, .kern: 12, .foregroundColor: NSColor(cgColor: colour(0xe9e4d8))!])
        let line = CTLineCreateWithAttributedString(name)
        let box = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
        c.textPosition = CGPoint(x: 512 - box.midX, y: 470 - box.midY)
        CTLineDraw(line, c)
    }
    return c.makeImage()!
}

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
for points in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let name = "icon_\(points)x\(points)\(scale == 2 ? "@2x" : "").png"
        try NSBitmapImageRep(cgImage: icon(points * scale)).representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(name))
    }
}
