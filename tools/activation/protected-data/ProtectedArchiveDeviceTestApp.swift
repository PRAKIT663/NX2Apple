import Foundation
import SwiftUI

@_silgen_name("nxpa_archive_consumer_test")
private func nativeConsumerTest(_ path: UnsafePointer<CChar>) -> Int32
@_silgen_name("nxpa_archive_denied_test")
private func nativeDeniedTest(_ path: UnsafePointer<CChar>) -> Int32

// Public original test fixture and local authorization service; no production
// endpoint, credential, game data or license is used in this application.
private final class FixtureAuthorization: @unchecked Sendable {
    static let shared = FixtureAuthorization()
    private let lock = NSLock()
    private var granted = false
    private var successful = 0
    func reset() { lock.lock(); granted = false; successful = 0; lock.unlock() }
    func set(_ value: Bool) { lock.lock(); granted = value; lock.unlock() }
    func request() -> Bool {
        lock.lock(); defer { lock.unlock() }
        if granted { successful += 1 }
        return granted
    }
    func count() -> Int { lock.lock(); defer { lock.unlock() }; return successful }
}

private final class FixtureProtocol: URLProtocol, @unchecked Sendable {
    override class func canInit(with request: URLRequest) -> Bool { request.url?.host == "example.invalid" }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        do {
            guard let url = request.url, url.path == "/data-key", request.httpMethod == "POST"
            else { throw URLError(.badURL) }
            var bytes = request.httpBody ?? Data()
            if bytes.isEmpty, let stream = request.httpBodyStream {
                stream.open(); defer { stream.close() }
                var buffer = [UInt8](repeating: 0, count: 4096)
                while stream.hasBytesAvailable {
                    let n = stream.read(&buffer, maxLength:buffer.count)
                    if n <= 0 { break }
                    bytes.append(contentsOf:buffer.prefix(n))
                }
            }
            guard let body = try JSONSerialization.jsonObject(with:bytes) as? [String:Any],
                  body["game"] as? String == "demo",
                  body["installationToken"] as? String == String(repeating:"a",count:64),
                  let id = body["packageId"] as? String else { throw URLError(.cannotParseResponse) }
            let allowed = FixtureAuthorization.shared.request()
            let reply:[String:Any] = allowed ?
                ["allowed":true, "packageId":id,
                 "keyHex":(0..<32).map{String(format:"%02x",$0)}.joined(),
                 "expiresAt":Int64(Date().timeIntervalSince1970)+12] :
                ["error":"not_authorized"]
            let response = HTTPURLResponse(url:url,statusCode:allowed ? 200:403,
                httpVersion:"HTTP/1.1",headerFields:["Cache-Control":"no-store"])!
            client?.urlProtocol(self,didReceive:response,cacheStoragePolicy:.notAllowed)
            client?.urlProtocol(self,didLoad:try JSONSerialization.data(withJSONObject:reply))
            client?.urlProtocolDidFinishLoading(self)
        } catch { client?.urlProtocol(self,didFailWithError:error) }
    }
}

@MainActor
private final class DeviceTestModel: ObservableObject {
    @Published var status = "Ready"
    @Published var results: [String] = []
    @Published var busy = false
    private enum Failure: Error { case missingFixture, conditionFailed }
    private var gate: ProtectedArchiveLaunchGate?
    private var path: String?
    private var starts = 0
    private var stops = 0
    private var lost = false

    private func record(_ condition: Bool, _ label: String) throws {
        results.append((condition ? "PASS · " : "FAIL · ") + label)
        guard condition else { throw Failure.conditionFailed }
    }
    private func launch(_ gate: ProtectedArchiveLaunchGate) async -> Bool {
        await withCheckedContinuation { c in
            gate.start(requiredNames:["archive.img"],startConsumer:{ paths in
                self.starts += 1
                self.path = paths["archive.img"]
                guard let path = self.path else { return false }
                return path.withCString{nativeConsumerTest($0)} == 0
            }, stopConsumer:{ self.stops += 1 },
               onAccessLost:{ self.lost = true }, completion:{ c.resume(returning:$0) })
        }
    }
    private func waitUntil(_ condition: @escaping () -> Bool, seconds: Double) async -> Bool {
        let end = ProcessInfo.processInfo.systemUptime + seconds
        while ProcessInfo.processInfo.systemUptime < end {
            if condition() { return true }
            try? await Task.sleep(nanoseconds:100_000_000)
        }
        return condition()
    }
    func run() {
        guard !busy else { return }
        busy = true
        results = []
        status = "Testing"
        path = nil; starts = 0; stops = 0; lost = false
        FixtureAuthorization.shared.reset()
        Task {
            defer { gate?.stop(); gate = nil; busy = false }
            do {
                guard let manifest = Bundle.main.url(forResource:"manifest",withExtension:"json",
                                                       subdirectory:"Fixture") else { throw Failure.missingFixture }
                let collection = try ProtectedArchiveCollection(manifestURL:manifest,appID:"demo",opener:{ file,_ in
                    let config = URLSessionConfiguration.ephemeral
                    config.protocolClasses = [FixtureProtocol.self]
                    return try await ProtectedDataSession.open(file:file,endpoint:URL(string:"https://example.invalid")!,
                             game:"demo",installationToken:String(repeating:"a",count:64),configuration:config)
                })
                let access = ProtectedArchiveLaunchGate(collection:collection)
                gate = access
                let denied = await launch(access)
                try record(!denied && starts == 0,"Locked before authorization")
                FixtureAuthorization.shared.set(true)
                let allowed = await launch(access)
                try record(allowed && starts == 1,"Read authenticated archive and mapped range")
                guard let path else { throw Failure.conditionFailed }
                let renewed = await waitUntil({ FixtureAuthorization.shared.count() >= 2 },seconds:15)
                try? await Task.sleep(nanoseconds:500_000_000)
                try record(renewed && !lost && path.withCString{nativeConsumerTest($0)} == 0,
                           "Automatically renewed without another code")
                FixtureAuthorization.shared.set(false)
                let revoked = await waitUntil({ self.lost },seconds:15)
                try record(revoked && stops == 1,"Stopped automatically after access was revoked")
                try record(path.withCString{nativeDeniedTest($0)} == 0,"Further native reads denied")
                status = "ALL TESTS PASSED"
            } catch {
                status = "TEST FAILED"
                if !results.contains(where:{$0.hasPrefix("FAIL")}) {
                    results.append("FAIL · Fixture or authorization error")
                }
            }
        }
    }
}

@main
struct ProtectedArchiveDeviceTestApp: App {
    @StateObject private var model = DeviceTestModel()
    var body: some Scene {
        WindowGroup {
            ScrollView {
                VStack(alignment:.leading,spacing:16) {
                    Text("Archive Access Test").font(.largeTitle.bold())
                    Text("Original sample only · test on iPhone").foregroundStyle(.secondary)
                    Text(model.status).font(.title2.bold())
                    ForEach(Array(model.results.enumerated()),id:\.offset) { _, line in
                        Text(line).font(.body)
                            .frame(maxWidth:.infinity,alignment:.leading)
                            .padding().background(.thinMaterial,in:RoundedRectangle(cornerRadius:12))
                    }
                    if model.busy { ProgressView("Checking access and automatic renewal…") }
                    Button("Run all tests") { model.run() }
                        .buttonStyle(.borderedProminent).disabled(model.busy)
                    Text("Keep this app open for about 20 seconds. The authorization server is simulated locally, and the fixture uses a public test key. No production server or game files are used.")
                        .font(.footnote).foregroundStyle(.secondary)
                }.padding(22)
            }
        }
    }
}
