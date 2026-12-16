import Foundation

enum McpServerAuth: String, CaseIterable, Identifiable {
    case none = "static"
    case token
    case oauth

    var id: String { rawValue }

    var title: String {
        switch self {
        case .none: "None"
        case .token: "Token"
        case .oauth: "OAuth"
        }
    }
}

struct McpServer: Decodable, Hashable, Identifiable {
    let name: String
    let label: String
    let hint: String?
    let url: String
    let auth: String
    let scope: String?
    let client_id: String?
    let tools: [String]
    let enabled: Bool
    let shared: Bool
    let can_manage: Bool
    let has_token: Bool
    let has_client_secret: Bool
    let created_at: String?
    let updated_at: String?

    var id: String { name }
    var displayName: String { label.isEmpty ? name : label }
    var authKind: McpServerAuth? { McpServerAuth(rawValue: auth) }
    var host: String { URL(string: url)?.host(percentEncoded: false) ?? url }
}

struct CurrentUser: Decodable, Hashable {
    let email: String
    let is_superuser: Bool
}

extension API {
    private func mcpServerPath(_ name: String) -> String {
        "/api/integrations/mcp-servers/\(name.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? name)/"
    }

    func currentUser() async throws -> CurrentUser {
        try await json(CurrentUser.self, "GET", "/api/users/me/")
    }

    func mcpServers() async throws -> [McpServer] {
        try await json([McpServer].self, "GET", "/api/integrations/mcp-servers/")
    }

    func createMcpServer(_ body: [String: Any]) async throws -> McpServer {
        try await json(McpServer.self, "POST", "/api/integrations/mcp-servers/", body: body)
    }

    func updateMcpServer(_ name: String, _ body: [String: Any]) async throws -> McpServer {
        try await json(McpServer.self, "PATCH", mcpServerPath(name), body: body)
    }

    func deleteMcpServer(_ name: String) async throws {
        try await ok("DELETE", mcpServerPath(name))
    }
}
