import Foundation
import Network

/// Generic app adapter. The authorized caller owns the server URL, installation
/// token and pinned key. Network recovery rechecks the existing client; it does
/// not generate a new code, accept unsigned access, or alter server records.
@MainActor public final class OfflineReconnectMonitor {
    private let client:OfflineLicenseClient
    private let monitor=NWPathMonitor()
    private let queue=DispatchQueue(label:"offline-license-reconnect")
    private var lastOnline:Bool?
    private var task:Task<Void,Never>?
    private var started=false
    private let receive:(Result<OfflineLicenseClient.Access,Error>)->Void
    public init(client:OfflineLicenseClient,receive:@escaping (Result<OfflineLicenseClient.Access,Error>)->Void) {
        self.client=client;self.receive=receive
    }
    public func start() {
        guard !started else{return}
        started=true
        monitor.pathUpdateHandler={[weak self] path in
            let online=path.status == .satisfied
            Task { @MainActor [weak self] in self?.update(online) }
        }
        monitor.start(queue:queue)
    }
    private func update(_ online:Bool) {
        let was=lastOnline;lastOnline=online
        guard started,online,was != true,task==nil else{return}
        task=Task { [weak self] in
            guard let self else{return}
            defer {self.task=nil}
            do {
                let access=try await self.client.check()
                if !Task.isCancelled {self.receive(.success(access))}
            } catch {
                if !Task.isCancelled {self.receive(.failure(error))}
            }
        }
    }
    /// Terminal stop; create a new monitor for a new lifecycle.
    public func stop() {
        started=false
        monitor.cancel()
        task?.cancel()
    }
    deinit {monitor.cancel();task?.cancel()}
}
