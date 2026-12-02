import Foundation

/// Objective-C-compatible entry point for an app that already has an activation token.
/// The app owns the access object and must pause native reads while renewing a lease.
/// Neither the activation code nor the data key is passed to the C reader.
@objc public final class ProtectedDataAccess: NSObject {
    private let file: URL
    private let endpoint: URL
    private let game: String
    private let installationToken: String
    private let lock = NSLock()
    private var current: UInt64 = 0
    private var generation: UInt64 = 0

    @objc public init(file: URL, endpoint: URL, game: String, installationToken: String) {
        self.file = file
        self.endpoint = endpoint
        self.game = game
        self.installationToken = installationToken
        super.init()
    }

    /// A new handle is returned only after the server approves the installation.
    /// No second activation code is needed. Call on startup and on lease renewal.
    /// Completion is delivered on the main queue. Zero indicates failure.
    @objc public func authorize(_ completion: @escaping (UInt64) -> Void) {
        lock.lock()
        generation &+= 1
        let request = generation
        // Fail closed during renewal; native code should stop reads before calling.
        let old = current
        current = 0
        lock.unlock()
        nxpd_close(old)
        Task {
            let session = try? await ProtectedDataSession.open(
                file: file, endpoint: endpoint, game: game, installationToken: installationToken)
            let handle = self.finish(session, request: request)
            DispatchQueue.main.async {
                completion(self.isCurrent(handle, request: request) ? handle : 0)
            }
        }
    }

    private func finish(_ session: ProtectedDataSession?, request: UInt64) -> UInt64 {
        lock.lock(); defer { lock.unlock() }
        guard request == generation, let session else { return 0 }
        current = ProtectedDataNativeBridge.retain(session)
        return current
    }

    private func isCurrent(_ handle: UInt64, request: UInt64) -> Bool {
        lock.lock(); defer { lock.unlock() }
        return request == generation && current == handle
    }

    @objc public func close() {
        lock.lock()
        generation &+= 1
        let old = current
        current = 0
        lock.unlock()
        nxpd_close(old)
    }

    deinit { close() }
}
