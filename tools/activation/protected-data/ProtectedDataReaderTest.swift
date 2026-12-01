import Foundation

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
        print("PASS: native Swift CryptoKit and same-installation session; no second activation code")
    }
}
