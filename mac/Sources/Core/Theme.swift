import SwiftUI
#if os(macOS)
import AppKit
#endif

enum Appearance: String, CaseIterable, Identifiable {
    case system, light, dark

    static let key = "appearance"

    var id: String { rawValue }
    var label: String { rawValue.capitalized }

    var scheme: ColorScheme? {
        switch self {
        case .system: nil
        case .light: .light
        case .dark: .dark
        }
    }
}

struct AppearanceModifier: ViewModifier {
    @AppStorage(Appearance.key) private var appearance: Appearance = .system

    func body(content: Content) -> some View {
        #if os(macOS)
        content
            .tint(StudioLogo.brandGreen)
            .onAppear { apply(appearance.scheme) }
            .onChange(of: appearance) { _, value in apply(value.scheme) }
        #else
        content
            .tint(StudioLogo.brandGreen)
            .preferredColorScheme(appearance.scheme)
        #endif
    }

    #if os(macOS)
    private func apply(_ scheme: ColorScheme?) {
        NSApp.appearance = scheme.map { NSAppearance(named: $0 == .dark ? .darkAqua : .aqua) } ?? nil
    }
    #endif
}

struct AppearancePicker: View {
    @AppStorage(Appearance.key) private var appearance: Appearance = .system

    var body: some View {
        Picker("Appearance", selection: $appearance) {
            ForEach(Appearance.allCases) { Text($0.label).tag($0) }
        }
        .pickerStyle(.segmented)
    }
}

extension View {
    func studioTheme() -> some View { modifier(AppearanceModifier()) }
}
