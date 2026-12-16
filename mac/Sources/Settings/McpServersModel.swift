import SwiftUI

@Observable @MainActor
final class McpServersModel {
    var servers: [McpServer] = []
    var integrations: [String: IntegrationOption] = [:]
    var canShare = false
    var loaded = false
    var error: String?

    var builtInIntegrations: [IntegrationOption] {
        let serverNames = Set(servers.map(\.name))
        return integrations.values
            .filter { !serverNames.contains($0.name) && $0.kind != "webhook" }
            .sorted { $0.label.localizedCaseInsensitiveCompare($1.label) == .orderedAscending }
    }

    func reload(_ api: API) async {
        do {
            async let s = api.mcpServers()
            async let i = try? api.integrations()
            async let u = try? api.currentUser()
            let (servers, integrations, user) = try await (s, i, u)
            self.servers = servers.sorted { $0.displayName.localizedCaseInsensitiveCompare($1.displayName) == .orderedAscending }
            if let integrations {
                self.integrations = Dictionary(integrations.map { ($0.name, $0) }, uniquingKeysWith: { first, _ in first })
            }
            if let user { canShare = user.is_superuser }
            error = nil
        } catch {
            self.error = error.localizedDescription
        }
        loaded = true
    }

    func reloadStatus(_ api: API) async {
        if let integrations = try? await api.integrations() {
            self.integrations = Dictionary(integrations.map { ($0.name, $0) }, uniquingKeysWith: { first, _ in first })
        }
    }
}
