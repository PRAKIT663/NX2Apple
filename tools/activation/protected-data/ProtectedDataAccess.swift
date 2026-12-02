import Foundation

/// A native app owns one access object per protected file. A successful
/// authorization returns an opaque handle that remains stable across renewal.
/// No key or second activation code is exposed to the native consumer.
@objc public final class ProtectedDataAccess: NSObject {
    private let opener: () async throws -> ProtectedDataSession
    private let refreshDelay: (ProtectedDataSession) -> TimeInterval
    private let lock = NSLock()
    private var current: UInt64 = 0
    private var generation: UInt64 = 0
    private var renewal: DispatchWorkItem?
    private var onLost: (() -> Void)?

    @objc public convenience init(file: URL, endpoint: URL, game: String, installationToken: String) {
        self.init(opener: {
            try await ProtectedDataSession.open(file: file, endpoint: endpoint, game: game,
                                                installationToken: installationToken)
        })
    }

    // Inject the service and renewal interval only in local tests.
    init(opener: @escaping () async throws -> ProtectedDataSession,
         refreshDelay: @escaping (ProtectedDataSession) -> TimeInterval = { $0.renewalDelay }) {
        self.opener = opener
        self.refreshDelay = refreshDelay
        super.init()
    }

    /// Completion is delivered on the main queue. Zero indicates failure.
    /// Explicit reauthorization closes the previous handle. Automatic
    /// renewal preserves it when the same package remains authorized.
    @objc public func authorize(_ completion: @escaping (UInt64) -> Void) {
        authorize(completion, onAccessLost: {})
    }

    /// An app must stop consuming the resource and discard mapped/cached
    /// plaintext when this callback fires, including on a network failure.
    @objc public func authorize(_ completion: @escaping (UInt64) -> Void,
                                onAccessLost: @escaping () -> Void) {
        lock.lock()
        generation &+= 1
        let request = generation
        renewal?.cancel()
        renewal = nil
        let old = current
        current = 0
        onLost = onAccessLost
        lock.unlock()
        nxpd_close(old)
        Task {
            let session = try? await opener()
            let handle = self.finishInitial(session, request: request)
            DispatchQueue.main.async {
                completion(self.isCurrent(handle, request: request) ? handle : 0)
            }
        }
    }

    private func finishInitial(_ session: ProtectedDataSession?, request: UInt64) -> UInt64 {
        lock.lock(); defer { lock.unlock() }
        guard request == generation, let session else { return 0 }
        current = ProtectedDataNativeBridge.retain(session)
        if current != 0 { scheduleLocked(session, request: request, handle: current) }
        return current
    }

    private func scheduleLocked(_ session: ProtectedDataSession, request: UInt64, handle: UInt64) {
        let item = DispatchWorkItem { [weak self] in self?.refresh(request: request, handle: handle) }
        renewal = item
        DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + refreshDelay(session), execute: item)
    }

    private func refresh(request: UInt64, handle: UInt64) {
        guard isCurrent(handle, request: request) else { return }
        Task {
            let session = try? await opener()
            self.finishRefresh(session, request: request, handle: handle)
        }
    }

    private func finishRefresh(_ session: ProtectedDataSession?, request: UInt64, handle: UInt64) {
        lock.lock()
        guard request == generation, current == handle else { lock.unlock(); return }
        if let session, ProtectedDataNativeBridge.renew(handle, with: session) {
            scheduleLocked(session, request: request, handle: handle)
            lock.unlock()
            return
        }
        // Fail closed, rather than continue with a cached key on denial.
        nxpd_close(handle)
        renewal = nil
        current = 0
        let callback = onLost
        onLost = nil
        lock.unlock()
        DispatchQueue.main.async {
            if self.isCurrent(0, request: request) { callback?() }
        }
    }

    private func isCurrent(_ handle: UInt64, request: UInt64) -> Bool {
        lock.lock(); defer { lock.unlock() }
        return request == generation && current == handle
    }

    @objc public func close() {
        lock.lock()
        generation &+= 1
        renewal?.cancel()
        renewal = nil
        onLost = nil
        let old = current
        current = 0
        lock.unlock()
        nxpd_close(old)
    }

    deinit { close() }
}
