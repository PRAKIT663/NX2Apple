import Foundation

/// Own one gate for the lifetime of a protected native consumer. The app calls
/// start after its existing activation succeeds, and stop before teardown.
/// The two consumer closures run on the main actor. stopConsumer must stop or
/// join native readers and discard their plaintext mappings before returning.
@MainActor
@objc public final class ProtectedArchiveLaunchGate: NSObject {
    private let collection: ProtectedArchiveCollection
    private var generation: UInt64 = 0
    private var authorizing = false
    private var running = false
    private var stopping = false
    private var stopConsumer: (() -> Void)?

    @objc public init(collection: ProtectedArchiveCollection) {
        self.collection = collection
        super.init()
    }

    /// Call startConsumer only when all explicitly required archive paths are
    /// authorized. Never fall back to raw files if completion returns false.
    @objc public func start(requiredNames: [String],
                            startConsumer: @escaping ([String: String]) -> Bool,
                            stopConsumer: @escaping () -> Void,
                            onAccessLost: @escaping () -> Void,
                            completion: @escaping (Bool) -> Void) {
        guard !authorizing, !running, !stopping, !requiredNames.isEmpty,
              Set(requiredNames).count == requiredNames.count else {
            completion(false); return
        }
        generation &+= 1
        let request = generation
        authorizing = true
        collection.authorize({ [weak self] allowed in
            guard let self, self.generation == request, self.authorizing else {
                completion(false); return
            }
            guard allowed else { self.stop(); completion(false); return }
            var paths: [String: String] = [:]
            for name in requiredNames {
                guard let path = self.collection.logicalPath(forOriginalName: name) else {
                    self.stop(); completion(false); return
                }
                paths[name] = path
            }
            self.authorizing = false
            self.running = true
            self.stopConsumer = stopConsumer
            let started = startConsumer(paths)
            guard self.generation == request else { completion(false); return }
            if !started { self.stop() }
            completion(started)
        }, onAccessLost: { [weak self] in
            guard let self, self.generation == request, self.running else { return }
            self.stop()
            onAccessLost()
        })
    }

    /// Stop the consumer first, then invalidate its handles and clear archives.
    /// If access was revoked, the collection has already invalidated handles.
    /// An authorization in flight cannot start a consumer after stop.
    @objc public func stop() {
        guard !stopping else { return }
        stopping = true
        defer { stopping = false }
        generation &+= 1
        authorizing = false
        let shutdown = stopConsumer
        stopConsumer = nil
        running = false
        shutdown?()
        collection.close()
    }
}
