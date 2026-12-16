#if os(macOS)
import AppKit
#endif
import SwiftUI

struct StudioLogo: View {
    static let brandGreen = Color(red: 0x0F / 255, green: 0x8D / 255, blue: 0x5C / 255)

    var body: some View {
        Canvas { context, size in
            let cell = min(size.width / CGFloat(Self.columns), size.height / CGFloat(Self.rows.count))
            let origin = CGPoint(
                x: (size.width - cell * CGFloat(Self.columns)) / 2,
                y: (size.height - cell * CGFloat(Self.rows.count)) / 2
            )
            for (index, color) in Self.palette.enumerated() {
                let key = Character(String(index))
                var path = Path()
                for (r, row) in Self.rows.enumerated() {
                    for (c, ch) in row.enumerated() where ch == key {
                        path.addRect(CGRect(
                            x: origin.x + CGFloat(c) * cell, y: origin.y + CGFloat(r) * cell,
                            width: cell, height: cell
                        ))
                    }
                }
                context.fill(path, with: .color(color))
            }
        }
        .aspectRatio(CGFloat(Self.columns) / CGFloat(Self.rows.count), contentMode: .fit)
        .accessibilityLabel("Studio")
    }

    private static let palette: [Color] = ([0x0E3B23, 0x3DBA68, 0x8BE3A4, 0x22924F, 0x17703F, 0x0A3D24, 0xFFFFFF, 0xF5F0E4, 0xE3DCCB, 0xF49AB4] as [Int]).map { (hex: Int) -> Color in
        let red = Double((hex >> 16) & 0xFF) / 255
        let green = Double((hex >> 8) & 0xFF) / 255
        let blue = Double(hex & 0xFF) / 255
        return Color(red: red, green: green, blue: blue)
    }

    private static let columns = 14

    private static let rows: [[Character]] = [
        ".........00...",
        "...00...0110..",
        "..01100012310.",
        ".01231114440..",
        "..014434000...",
        "...000140.....",
        "...55014055...",
        "..5666776665..",
        ".566777777765.",
        "56677777777765",
        "56776677766785",
        "56776577765785",
        "56777777777785",
        "56797577579785",
        "56777755777785",
        "56777777777785",
        "56777777777785",
        ".567777777785.",
        "..5678888785..",
        "..5685555685..",
        "...55....55...",
    ].map(Array.init)
}

struct StudioAppIcon: View {
    var body: some View {
        GeometryReader { geo in
            let s = geo.size.width / 1024
            ZStack {
                RoundedRectangle(cornerRadius: 185.4 * s, style: .continuous)
                    .fill(LinearGradient(
                        colors: [Color(red: 0xF4 / 255, green: 0xFB / 255, blue: 0xF7 / 255),
                                 Color(red: 0xCD / 255, green: 0xEB / 255, blue: 0xDC / 255)],
                        startPoint: .top, endPoint: .bottom
                    ))
                    .shadow(color: .black.opacity(0.3), radius: 10 * s, y: 10 * s)
                    .frame(width: 824 * s, height: 824 * s)
                StudioLogo()
                    .frame(width: 14 * 26 * s)
            }
            .frame(width: geo.size.width, height: geo.size.height)
        }
        .aspectRatio(1, contentMode: .fit)
    }

    #if os(macOS)
    @MainActor static func image(size: CGFloat = 512) -> NSImage? {
        let renderer = ImageRenderer(content: StudioAppIcon().frame(width: size, height: size))
        renderer.scale = 2
        return renderer.nsImage
    }
    #endif
}
