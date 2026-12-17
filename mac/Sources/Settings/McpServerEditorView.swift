import SwiftUI

struct McpServerEditorView: View {
    let server: McpServer?
    let canShare: Bool
    var onSaved: (McpServer) -> Void

    @Environment(AppStore.self) private var app
    @Environment(\.dismiss) private var dismiss

    @State private var name = ""
    @State private var label = ""
    @State private var url = ""
    @State private var auth = McpServerAuth.none
    @State private var token = ""
    @State private var clientID = ""
    @State private var clientSecret = ""
    @State private var scope = ""
    @State private var tools = ""
    @State private var hint = ""
    @State private var enabled = true
    @State private var shared = false
    @State private var saving = false
    @State private var error: String?

    private var isEdit: Bool { server != nil }
    private var trimmedName: String { name.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var trimmedURL: String { url.trimmingCharacters(in: .whitespacesAndNewlines) }
    private var canSave: Bool { !trimmedName.isEmpty && !trimmedURL.isEmpty && !saving }

    var body: some View {
        NavigationStack {
            Form {
                if let error {
                    Section {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .foregroundStyle(.red)
                            .textSelection(.enabled)
                    }
                }
                Section {
                    if isEdit {
                        LabeledContent("Name") { Text(name).font(.callout.monospaced()).textSelection(.enabled) }
                    } else {
                        TextField("Name", text: $name, prompt: Text("github"))
                            .autocorrectionDisabled()
                            #if os(iOS)
                            .textInputAutocapitalization(.never)
                            #endif
                            .onChange(of: name) { _, value in
                                let slug = Self.slug(value)
                                if slug != value { name = slug }
                            }
                    }
                    TextField("Label", text: $label, prompt: Text("GitHub"))
                    TextField("URL", text: $url, prompt: Text("https://example.com/mcp"))
                        .autocorrectionDisabled()
                        #if os(iOS)
                        .textInputAutocapitalization(.never)
                        .keyboardType(.URL)
                        #endif
                } footer: {
                    if !isEdit {
                        Text("Lowercase letters, numbers, hyphens and underscores. Can’t be changed later.")
                    }
                }
                Section("Authentication") {
                    Picker("Authentication", selection: $auth) {
                        ForEach(McpServerAuth.allCases) { Text($0.title).tag($0) }
                    }
                    switch auth {
                    case .none:
                        EmptyView()
                    case .token:
                        SecureField("Token", text: $token, prompt: Text(secretPrompt(stored: server?.has_token, fallback: "Required")))
                    case .oauth:
                        TextField("Client ID", text: $clientID, prompt: Text("Optional"))
                            .autocorrectionDisabled()
                        SecureField("Client secret", text: $clientSecret,
                                    prompt: Text(secretPrompt(stored: server?.has_client_secret, fallback: "Optional")))
                        TextField("Scope", text: $scope, prompt: Text("Optional"))
                            .autocorrectionDisabled()
                    }
                }
                Section {
                    TextField("Tools", text: $tools, prompt: Text("All tools"))
                        .autocorrectionDisabled()
                    TextField("Hint", text: $hint, prompt: Text("Shown when the server needs setup"), axis: .vertical)
                    Toggle("Enabled", isOn: $enabled)
                    if canShare {
                        Toggle("Shared with everyone", isOn: $shared)
                    }
                } footer: {
                    Text("Separate tool names with commas. Leave empty to use every tool the server offers.")
                }
            }
            .formStyle(.grouped)
            #if os(macOS)
            .toggleStyle(.checkbox)
            #else
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .navigationTitle(isEdit ? "Edit \(server?.displayName ?? "Server")" : "New MCP Server")
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel") { dismiss() }
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { Task { await save() } }
                        .disabled(!canSave)
                }
            }
            .disabled(saving)
        }
        #if os(macOS)
        .frame(minWidth: 460, idealWidth: 500, minHeight: 480, idealHeight: 560)
        #endif
        .onAppear(perform: fill)
    }

    private func secretPrompt(stored: Bool?, fallback: String) -> String {
        guard isEdit else { return fallback }
        return stored == true ? "Stored, leave empty to keep" : "Not set"
    }

    private static func slug(_ text: String) -> String {
        let allowed = Set("abcdefghijklmnopqrstuvwxyz0123456789-_")
        return String(text.lowercased().map { $0 == " " ? "-" : $0 }.filter { allowed.contains($0) })
    }

    private func fill() {
        guard let server else { return }
        name = server.name
        label = server.label
        url = server.url
        auth = server.authKind ?? .none
        clientID = server.client_id ?? ""
        scope = server.scope ?? ""
        tools = server.tools.joined(separator: ", ")
        hint = server.hint ?? ""
        enabled = server.enabled
        shared = server.shared
    }

    private func save() async {
        guard canSave else { return }
        saving = true
        defer { saving = false }
        var fields: [String: Any] = [
            "label": label.trimmingCharacters(in: .whitespacesAndNewlines),
            "url": trimmedURL,
            "auth": auth.rawValue,
            "client_id": clientID.trimmingCharacters(in: .whitespacesAndNewlines),
            "scope": scope.trimmingCharacters(in: .whitespacesAndNewlines),
            "tools": tools.split(separator: ",").map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty },
            "hint": hint.trimmingCharacters(in: .whitespacesAndNewlines),
            "enabled": enabled,
        ]
        if !isEdit { fields["name"] = trimmedName }
        if auth == .token, !token.isEmpty { fields["token"] = token }
        if auth == .oauth, !clientSecret.isEmpty { fields["client_secret"] = clientSecret }
        if canShare { fields["shared"] = shared }
        do {
            let saved = if let server {
                try await app.api.updateMcpServer(server.name, fields)
            } else {
                try await app.api.createMcpServer(fields)
            }
            onSaved(saved)
            dismiss()
        } catch {
            self.error = error.localizedDescription
        }
    }
}
