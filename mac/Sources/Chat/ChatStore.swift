import Foundation

@Observable @MainActor
final class ChatStore {
    let app: AppStore
    var threadID: String?
    var agentID: String?
    var messages: [ChatMessage] = []
    var streaming = false
    var detached = false
    var loading = false
    var error: String?
    var restoredDraft: String?
    private(set) var failedThreadID: String?

    var canRetry: Bool { failedThreadID != nil && failedThreadID == threadID }
    private(set) var isDurable = false
    var canCancelReply: Bool { detached || (streaming && isDurable) }

    @ObservationIgnored private var task: Task<Void, Never>?
    @ObservationIgnored private var generation = 0
    @ObservationIgnored private var session = 0
    @ObservationIgnored private var creating: Task<String, Error>?
    @ObservationIgnored private var unsent: (id: String, text: String)?
    @ObservationIgnored private var reply: ChatMessage?
    @ObservationIgnored private var lastPublish: ContinuousClock.Instant?
    @ObservationIgnored private var flushTask: Task<Void, Never>?
    @ObservationIgnored private var nextOffset: Int? {
        didSet { if (nextOffset != nil) != isDurable { isDurable = nextOffset != nil } }
    }
    private static let publishInterval = Duration.milliseconds(50)

    init(app: AppStore) { self.app = app }

    var api: API { app.api }
    var agent: Agent? { app.agents.first { $0.id == agentID } }

    func newChat(agent: String? = nil) {
        leave()
        session &+= 1
        creating = nil
        threadID = nil
        messages = []
        error = nil
        restoredDraft = nil
        failedThreadID = nil
        agentID = agent ?? agentID ?? app.agents.first?.id
    }

    func open(_ id: String) async {
        guard id != threadID || failedThreadID == id else { return }
        leave()
        session &+= 1
        let session = session
        creating = nil
        threadID = id
        messages = []
        error = nil
        restoredDraft = nil
        failedThreadID = nil
        if let thread = app.threads.first(where: { $0.id == id }) { agentID = thread.agent_id }
        loading = true
        do {
            let detail = try await api.threadDetail(id)
            guard self.session == session else { return }
            messages = detail.messages
            loading = false
            if detail.running { followRunningTurn(id) }
        } catch {
            guard self.session == session else { return }
            loading = false
            failedThreadID = id
            if !Self.isCancellation(error) { self.error = error.localizedDescription }
        }
    }

    func refresh() async {
        guard let id = threadID, !streaming, !loading else { return }
        if detached {
            continueReply()
            return
        }
        let session = session
        guard let detail = try? await api.threadDetail(id), self.session == session, !streaming else { return }
        messages = detail.messages
        if detail.running { followRunningTurn(id) }
    }

    func retry() async {
        guard let id = failedThreadID, id == threadID else { return }
        await open(id)
    }

    func ensureThread() async throws -> String {
        if let threadID { return threadID }
        let session = session
        let creation: Task<String, Error>
        if let creating {
            creation = creating
        } else {
            let agent = agentID
            creation = Task { try await self.api.createThread(agent: agent) }
            creating = creation
        }
        defer { if creating == creation { creating = nil } }
        let id = try await creation.value
        try Task.checkCancellation()
        guard self.session == session else { throw CancellationError() }
        if let threadID { return threadID }
        threadID = id
        app.route = .thread(id)
        return id
    }

    func send(_ text: String, attachments: [JSON] = []) {
        let text = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty || !attachments.isEmpty, !streaming else { return }
        generation &+= 1
        let token = generation
        streaming = true
        error = nil
        restoredDraft = nil
        var parts = attachments
        if !text.isEmpty { parts.append(.object(["type": .string("text"), "text": .string(text)])) }
        let userMessage = ChatMessage(id: UUID().uuidString, role: "user", parts: parts)
        messages.append(userMessage)
        unsent = (userMessage.id, text)
        task = Task {
            defer {
                if generation == token { streaming = false; task = nil }
            }
            do {
                let thread = try await ensureThread()
                try Task.checkCancellation()
                guard generation == token else { throw CancellationError() }
                unsent = nil
                let history = messages
                let reply = ChatMessage(id: UUID().uuidString, role: "assistant", parts: [])
                messages.append(reply)
                self.reply = reply
                lastPublish = nil
                nextOffset = nil
                try await api.chat(thread: thread, agent: agentID, messages: history) { event, id in
                    try self.receive(event, id: id, token: token)
                }
                guard generation == token else { return }
                closeReply(.object(["type": .string("finish")]))
                try? await app.refreshThreads()
            } catch {
                guard generation == token else { return }
                if unsent != nil { unsend() }
                if nextOffset != nil, !Self.isCancellation(error) {
                    reconnect(after: error)
                    return
                }
                closeReply(.object(["type": .string("abort")]))
                if !Self.isCancellation(error) { self.error = error.localizedDescription }
            }
        }
    }

    func continueReply(retry attempt: Int = 0) {
        guard let thread = threadID, reply != nil, !streaming else { return }
        generation &+= 1
        let token = generation
        streaming = true
        detached = false
        error = nil
        task = Task {
            defer {
                if generation == token { streaming = false; task = nil }
            }
            do {
                if attempt > 0 { try await Task.sleep(for: .seconds(min(1 << attempt, 16))) }
                let running = try await api.resume(thread: thread, offset: nextOffset ?? 0) { event, id in
                    try self.receive(event, id: id, token: token)
                }
                guard generation == token else { return }
                if running {
                    closeReply(.object(["type": .string("finish")]))
                } else {
                    reply = nil
                    if let detail = try? await api.threadDetail(thread), generation == token {
                        messages = detail.messages
                    }
                }
                try? await app.refreshThreads()
            } catch {
                guard generation == token, !Self.isCancellation(error) else { return }
                reconnect(after: error, attempt: attempt + 1)
            }
        }
    }

    func cancelReply() {
        guard let thread = threadID else { return stop() }
        guard nextOffset != nil || detached else { return stop() }
        let wasDetached = detached
        let session = session
        Task {
            do { try await api.stopTurn(thread: thread) } catch { self.error = error.localizedDescription }
            if wasDetached, self.session == session { continueReply() }
        }
    }

    private func followRunningTurn(_ thread: String) {
        guard reply == nil, !streaming else { return }
        let reply = ChatMessage(id: UUID().uuidString, role: "assistant", parts: [])
        messages.append(reply)
        self.reply = reply
        lastPublish = nil
        nextOffset = 0
        continueReply()
    }

    private func reconnect(after error: Error, attempt: Int = 1) {
        publishReply()
        streaming = false
        task = nil
        detached = true
        if attempt <= 4 {
            continueReply(retry: attempt)
        } else {
            self.error = error.localizedDescription
        }
    }

    func stop() {
        task?.cancel()
        task = nil
        generation &+= 1
        if unsent != nil { unsend() }
        streaming = false
        if nextOffset != nil, reply != nil {
            publishReply()
            detached = true
            return
        }
        closeReply(.object(["type": .string("abort")]))
    }

    private func leave() {
        stop()
        reply = nil
        detached = false
        nextOffset = nil
    }

    private func receive(_ event: JSON, id: Int?, token: Int) throws {
        guard generation == token else { throw CancellationError() }
        if let id { nextOffset = id + 1 }
        guard reply != nil else { return }
        try StreamReducer.apply(event, to: &reply!)
        switch event["type"]?.string {
        case "finish", "abort": closeReply(nil)
        case "error": publishReply()
        default: schedulePublish()
        }
    }

    private func schedulePublish() {
        guard let last = lastPublish, ContinuousClock.now - last < Self.publishInterval else {
            publishReply()
            return
        }
        guard flushTask == nil else { return }
        flushTask = Task { [weak self] in
            try? await Task.sleep(for: Self.publishInterval)
            guard !Task.isCancelled else { return }
            self?.publishReply()
        }
    }

    private func publishReply() {
        flushTask?.cancel()
        flushTask = nil
        lastPublish = .now
        guard let reply, let i = messages.lastIndex(where: { $0.id == reply.id }) else { return }
        if messages[i] != reply { messages[i] = reply }
    }

    private func closeReply(_ event: JSON?) {
        detached = false
        nextOffset = nil
        guard reply != nil else { return }
        if let event { try? StreamReducer.apply(event, to: &reply!) }
        publishReply()
        reply = nil
        lastPublish = nil
    }

    private func unsend() {
        guard let unsent else { return }
        self.unsent = nil
        guard let i = messages.lastIndex(where: { $0.id == unsent.id }) else { return }
        messages.remove(at: i)
        if !unsent.text.isEmpty { restoredDraft = unsent.text }
    }

    private static func isCancellation(_ error: Error) -> Bool {
        error is CancellationError || (error as? URLError)?.code == .cancelled
    }
}
