import AuthenticationServices
import SwiftUI

extension WebAuthenticationSession {
    private static let connectCallbackScheme = "studio"
    private static let connectReturnURL = "studio://connected"

    func connectIntegration(_ name: String, api: API) async throws {
        let start = try await api.connectIntegration(name, returnURL: Self.connectReturnURL)
        let callback: URL
        do {
            callback = try await authenticate(
                using: start, callbackURLScheme: Self.connectCallbackScheme, preferredBrowserSession: .shared
            )
        } catch ASWebAuthenticationSessionError.canceledLogin {
            return
        }
        let items = URLComponents(url: callback, resolvingAgainstBaseURL: false)?.queryItems ?? []
        let values = Dictionary(items.map { ($0.name, $0.value ?? "") }, uniquingKeysWith: { first, _ in first })
        if let error = values["error"] { throw APIError(message: "Couldn't connect: \(error)") }
        guard let code = values["code"], !code.isEmpty, let state = values["state"] else {
            throw APIError(message: "The sign-in didn't return a code. Try again.")
        }
        try await api.completeIntegration(name, code: code, state: state)
    }
}

struct IntegrationStatusBadge: View {
    let status: String

    var body: some View {
        Text(status.capitalized)
            .font(.caption)
            .foregroundStyle(status == "active" ? .green : .orange)
    }
}

struct IntegrationToolList: View {
    let toolNames: [String]

    var body: some View {
        FlowLayout(spacing: 4) {
            ForEach(toolNames, id: \.self) { name in
                Text(name)
                    .font(.caption.monospaced())
                    .padding(.horizontal, 6)
                    .padding(.vertical, 2)
                    .background(.quaternary, in: Capsule())
                    .textSelection(.enabled)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.vertical, 2)
    }
}
