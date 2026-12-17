import AuthenticationServices
import SwiftUI

struct McpServersView: View {
    @Environment(AppStore.self) private var app
    @Environment(\.webAuthenticationSession) private var webAuthenticationSession
    @State private var model = McpServersModel()
    @State private var editorTarget: EditorTarget?
    @State private var changingIntegration: String?
    @State private var connectionError: String?
    @State private var deleteError: String?
    @State private var integrationToDisconnect: IntegrationOption?
    @State private var serverToDelete: McpServer?

    private enum EditorTarget: Identifiable {
        case create
        case edit(McpServer)

        var id: String {
            switch self {
            case .create: ""
            case .edit(let server): server.name
            }
        }

        var server: McpServer? {
            if case .edit(let server) = self { server } else { nil }
        }
    }

    var body: some View {
        content
            #if os(iOS)
            .toolbar {
                ToolbarItem(placement: .primaryAction) {
                    Button("Add MCP Server", systemImage: "plus") { editorTarget = .create }
                }
            }
            #endif
            .task { await model.reload(app.api) }
            .sheet(item: $editorTarget) { target in
                McpServerEditorView(server: target.server, canShare: model.canShare) { _ in
                    Task { await model.reload(app.api) }
                }
            }
            .errorAlert("Couldn’t Change Connection", error: $connectionError)
            .errorAlert("Couldn’t Delete Server", error: $deleteError)
            .confirmationDialog("Disconnect \(integrationToDisconnect?.label ?? "")?",
                                isPresented: Binding(get: { integrationToDisconnect != nil },
                                                     set: { if !$0 { integrationToDisconnect = nil } }),
                                presenting: integrationToDisconnect) { option in
                Button("Disconnect", role: .destructive) { Task { await disconnect(option.name) } }
            } message: { option in
                Text("Agents can’t use \(option.label) for you until you connect it again in the browser.")
            }
            .confirmationDialog("Delete \(serverToDelete?.displayName ?? "")?",
                                isPresented: Binding(get: { serverToDelete != nil },
                                                     set: { if !$0 { serverToDelete = nil } }),
                                presenting: serverToDelete) { server in
                Button("Delete Server", role: .destructive) { Task { await delete(server.name) } }
            } message: { server in
                Text(server.shared
                     ? "Agents stop using \(server.displayName) for everyone it’s shared with."
                     : "Agents stop using \(server.displayName) and its stored credentials are removed.")
            }
    }

    @ViewBuilder private var content: some View {
        if !model.loaded {
            ProgressView().frame(maxWidth: .infinity, maxHeight: .infinity)
        } else if let error = model.error, model.servers.isEmpty {
            ErrorCallout(message: error) { Task { await model.reload(app.api) } }
                .padding()
                .frame(maxWidth: .infinity, maxHeight: .infinity)
        } else {
            Form {
                if !model.builtInIntegrations.isEmpty {
                    Section {
                        ForEach(model.builtInIntegrations) { option in
                            builtInRow(option)
                                .contextMenu { connectionActions(option, canConnect: canConnect(option)) }
                        }
                    } header: {
                        Text("Built-in")
                    } footer: {
                        Text("Set up by your server admin.")
                    }
                }
                Section {
                    if model.servers.isEmpty {
                        ContentUnavailableView {
                            Label("No MCP Servers", systemImage: "server.rack")
                        } description: {
                            Text("Add a server to give your agents its tools.")
                        } actions: {
                            Button("Add MCP Server") { editorTarget = .create }
                        }
                    }
                    ForEach(model.servers) { server in
                        row(server)
                            .contextMenu { actions(server) }
                    }
                } header: {
                    Text("MCP Servers")
                } footer: {
                    HStack(alignment: .firstTextBaseline) {
                        Text("Servers you add are private to you unless an admin shares them.")
                        #if os(macOS)
                        if !model.servers.isEmpty {
                            Spacer()
                            Button("Add MCP Server…") { editorTarget = .create }
                        }
                        #endif
                    }
                }
            }
            .formStyle(.grouped)
            .refreshable { await model.reload(app.api) }
        }
    }

    private func builtInRow(_ option: IntegrationOption) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                Text(option.label).lineLimit(1)
                Text(kindTitle(option.kind))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                if option.status != "active", let note = option.detail ?? option.hint, !note.isEmpty {
                    Text(note)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(2)
                }
            }
            Spacer(minLength: 8)
            if let status = option.status {
                IntegrationStatusBadge(status: status)
            }
            if changingIntegration == option.name {
                ProgressView().controlSize(.small)
            } else {
                if canConnect(option) {
                    Button("Connect") { Task { await connect(option.name) } }
                        .controlSize(.small)
                        .help("Sign in to \(option.label) in your browser")
                }
                actionsMenu(label: option.label) { connectionActions(option, canConnect: canConnect(option)) }
            }
        }
    }

    private func kindTitle(_ kind: String?) -> String {
        switch kind {
        case "api": "API"
        case "token": "Token"
        case "oauth": "OAuth"
        default: kind?.capitalized ?? ""
        }
    }

    private func row(_ server: McpServer) -> some View {
        HStack(spacing: 10) {
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text(server.displayName).lineLimit(1)
                    if server.shared {
                        Text("Shared")
                            .font(.caption2)
                            .padding(.horizontal, 5)
                            .padding(.vertical, 1)
                            .background(.quaternary, in: Capsule())
                            .help("Available to everyone on this server")
                    }
                }
                Text("\(server.host) · \(server.authKind?.title ?? server.auth)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            }
            Spacer(minLength: 8)
            status(server)
            if changingIntegration == server.name {
                ProgressView().controlSize(.small)
            } else {
                if canConnect(server) {
                    Button("Connect") { Task { await connect(server.name) } }
                        .controlSize(.small)
                        .help("Sign in to \(server.displayName) in your browser")
                }
                actionsMenu(label: server.displayName) { actions(server) }
            }
        }
    }

    private func actionsMenu(label: String, @ViewBuilder _ items: () -> some View) -> some View {
        Menu("Actions", systemImage: "ellipsis.circle", content: items)
            .labelStyle(.iconOnly)
            #if os(macOS)
            .menuStyle(.borderlessButton)
            #endif
            .menuIndicator(.hidden)
            .fixedSize()
            .help("Manage \(label)")
    }

    @ViewBuilder private func status(_ server: McpServer) -> some View {
        if !server.enabled {
            Text("Disabled").font(.caption).foregroundStyle(.secondary)
        } else if let option = model.integrations[server.name], let status = option.status {
            IntegrationStatusBadge(status: status)
                .help(option.detail ?? "")
        }
    }

    @ViewBuilder private func actions(_ server: McpServer) -> some View {
        if let option = model.integrations[server.name] {
            connectionActions(option, canConnect: canConnect(server))
        }
        if server.can_manage {
            Divider()
            Button("Edit…", systemImage: "pencil") { editorTarget = .edit(server) }
            Button("Delete…", systemImage: "trash", role: .destructive) { serverToDelete = server }
        }
    }

    @ViewBuilder private func connectionActions(_ option: IntegrationOption, canConnect: Bool) -> some View {
        if canConnect {
            Button("Connect", systemImage: "link") { Task { await connect(option.name) } }
        }
        Button("Reconnect", systemImage: "arrow.clockwise") { Task { await reconnect(option.name) } }
        if option.supports_connect == true, option.connected == true {
            Button("Disconnect…", systemImage: "xmark.circle", role: .destructive) { integrationToDisconnect = option }
        }
    }

    private func canConnect(_ server: McpServer) -> Bool {
        guard server.authKind == .oauth, let option = model.integrations[server.name] else { return false }
        return canConnect(option)
    }

    private func canConnect(_ option: IntegrationOption) -> Bool {
        option.supports_connect == true && option.connected != true
    }

    private func connect(_ name: String) async {
        await changeConnection(name) { try await webAuthenticationSession.connectIntegration(name, api: app.api) }
    }

    private func reconnect(_ name: String) async {
        await changeConnection(name) { try await app.api.reconnectIntegration(name) }
    }

    private func disconnect(_ name: String) async {
        await changeConnection(name) { try await app.api.disconnectIntegration(name) }
    }

    private func changeConnection(_ name: String, _ change: () async throws -> Void) async {
        changingIntegration = name
        defer { changingIntegration = nil }
        do {
            try await change()
        } catch {
            connectionError = error.localizedDescription
        }
        await model.reloadStatus(app.api)
    }

    private func delete(_ name: String) async {
        do {
            try await app.api.deleteMcpServer(name)
            await model.reload(app.api)
        } catch {
            deleteError = error.localizedDescription
        }
    }
}
