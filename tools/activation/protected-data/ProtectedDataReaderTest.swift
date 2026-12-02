import Foundation
@_silgen_name("nxpd_bridge_test")
private func nxpd_bridge_test(_ handle: UInt64, _ bytes: UnsafePointer<UInt8>, _ size: UInt64) -> Int32

private final class FixtureProtocol: URLProtocol, @unchecked Sendable {
    override class func canInit(with request: URLRequest) -> Bool { request.url?.host == "example.invalid" }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        do {
            guard let url = request.url, url.path == "/data-key", request.httpMethod == "POST" else {
                throw URLError(.badURL)
            }
            var bytes = request.httpBody ?? Data()
            if bytes.isEmpty, let stream = request.httpBodyStream {
                stream.open(); defer { stream.close() }
                var buffer = [UInt8](repeating: 0, count: 4096)
                while stream.hasBytesAvailable {
                    let n = stream.read(&buffer, maxLength: 4096)
                    if n <= 0 { break }
                    bytes.append(contentsOf: buffer.prefix(n))
                }
            }
            guard let body = try JSONSerialization.jsonObject(with: bytes) as? [String: Any],
                  body["game"] as? String == "demo",
                  let id = body["packageId"] as? String,
                  let token = body["installationToken"] as? String,
                  body["activationCode"] == nil else { throw URLError(.cannotParseResponse) }
            // No second password. The server recognizes an already-authorized test token.
            let allowed = token == String(repeating: "a", count: 64)
            let response: [String: Any] = allowed ?
                ["allowed": true, "packageId": id,
                 "keyHex": (0..<32).map { String(format: "%02x", $0) }.joined(),
                 "expiresAt": Int64(Date().timeIntervalSince1970)+300] :
                ["error": "not_authorized"]
            let data = try JSONSerialization.data(withJSONObject: response)
            let header = HTTPURLResponse(url: url, statusCode: allowed ? 200 : 403,
                                         httpVersion: "HTTP/1.1", headerFields: ["Cache-Control":"no-store"])!
            client?.urlProtocol(self, didReceive: header, cacheStoragePolicy: .notAllowed)
            client?.urlProtocol(self, didLoad: data)
            client?.urlProtocolDidFinishLoading(self)
        } catch { client?.urlProtocol(self, didFailWithError: error) }
    }
}

private actor RenewalProbe {
    private let session: ProtectedDataSession
    private var denied = false
    private(set) var requests = 0
    private(set) var lost = false
    init(session: ProtectedDataSession) { self.session = session }
    func open() throws -> ProtectedDataSession {
        requests += 1
        if denied { throw ProtectedDataSession.Failure.forbidden }
        return session
    }
    func revoke() { denied = true }
    func reportLost() { lost = true }
}

@main struct ProtectedDataReaderTest {
    static func main() async throws {
        let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let file = directory.appendingPathComponent("example.nxdata")
        let plain = try Data(contentsOf: directory.appendingPathComponent("original.txt"))
        let key = Data((0..<32).map { UInt8($0) })
        let reader = try ProtectedDataReader(url: file, keyData: key)
        precondition(reader.size == UInt64(plain.count))
        let all = try reader.read(offset: 0, count: plain.count)
        precondition(all == plain)
        let part = try reader.read(offset: 5, count: 11)
        precondition(part == plain.subdata(in: 5..<16))
        do {
            _ = try ProtectedDataReader(url: file, keyData: Data(repeating: 255, count: 32))
            fatalError("Wrong key accepted")
        } catch {}
        do {
            _ = try reader.read(offset: reader.size, count: 1)
            fatalError("Out-of-range read accepted")
        } catch {}
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FixtureProtocol.self]
        let endpoint = URL(string: "https://example.invalid")!
        let session = try await ProtectedDataSession.open(file: file, endpoint: endpoint, game: "demo",
                     installationToken: String(repeating: "a", count: 64), configuration: config)
        let unlocked = try session.read(offset: 0, count: plain.count)
        precondition(unlocked == plain)
        do {
            _ = try await ProtectedDataSession.open(file: file, endpoint: endpoint, game: "demo",
                installationToken: String(repeating: "b", count: 64), configuration: config)
            fatalError("Unauthorized session accepted")
        } catch ProtectedDataSession.Failure.forbidden {}
        let handle = ProtectedDataNativeBridge.retain(session)
        precondition(handle != 0)
        let bridgeResult = plain.withUnsafeBytes { raw in
            nxpd_bridge_test(handle, raw.bindMemory(to: UInt8.self).baseAddress!, UInt64(plain.count))
        }
        precondition(bridgeResult == 0, "Native C bridge result \(bridgeResult)")
        let renewalProbe = RenewalProbe(session: session)
        let access = ProtectedDataAccess(opener: { try await renewalProbe.open() },
                                         refreshDelay: { _ in 0.15 })
        let stableHandle: UInt64 = await withCheckedContinuation { continuation in
            access.authorize({ continuation.resume(returning: $0) },
                             onAccessLost: { Task { await renewalProbe.reportLost() } })
        }
        precondition(stableHandle != 0)
        for _ in 0..<100 {
            if await renewalProbe.requests >= 2 { break }
            try await Task.sleep(nanoseconds: 20_000_000)
        }
        let requests = await renewalProbe.requests
        precondition(requests >= 2, "No automatic lease renewal")
        var renewedSize: UInt64 = 0
        precondition(nxpd_size(stableHandle, &renewedSize) == 0 && renewedSize == UInt64(plain.count))
        // The same native handle remains usable after automatic renewal.
        var renewedBytes = [UInt8](repeating: 0, count: 256)
        let read = renewedBytes.withUnsafeMutableBytes {
            nxpd_read(stableHandle, 4090, $0.baseAddress, 256)
        }
        precondition(read == 256 && Data(renewedBytes) == plain[4090..<4346])
        await renewalProbe.revoke()
        for _ in 0..<100 {
            if await renewalProbe.lost { break }
            try await Task.sleep(nanoseconds: 20_000_000)
        }
        let lost = await renewalProbe.lost
        precondition(lost && nxpd_size(stableHandle, &renewedSize) != 0,
                     "Denied renewal must invalidate native handle")
        access.close()
        print("PASS: stable native file handle, automatic renewal, revoked renewal closes access")
        print("PASS: native Swift CryptoKit and same-installation session; no second activation code")
        print("PASS: native C bridge, cross-chunk and concurrent reads, range and closed-handle rejection")
    }
}
