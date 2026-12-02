import Foundation

/// A session for the app's existing, authorized installation token.
/// The server must validate the token and package entitlement before returning a key.
public final class ProtectedDataSession {
    public enum Failure: Error { case badEndpoint, malformedPackage, forbidden, invalidResponse, expired }
    private let reader: ProtectedDataReader
    // Use a monotonic clock for the received lease, not changes to device wall clock.
    private let leaseEnds: TimeInterval
    var isValid: Bool { ProcessInfo.processInfo.systemUptime < leaseEnds }
    var renewalDelay: TimeInterval {
        let remaining = max(0, leaseEnds - ProcessInfo.processInfo.systemUptime)
        return max(0.1, remaining - min(60, remaining / 2))
    }
    public let size: UInt64
    public let packageID: String

    private init(reader: ProtectedDataReader, expiresAt: Date) {
        self.reader = reader
        self.leaseEnds = ProcessInfo.processInfo.systemUptime + max(0, expiresAt.timeIntervalSinceNow)
        self.size = reader.size; self.packageID = reader.packageID
    }

    private struct RequestBody: Encodable {
        let game: String
        let installationToken: String
        let packageId: String
    }
    private struct Reply: Decodable {
        let allowed: Bool
        let packageId: String
        let keyHex: String
        let expiresAt: Int64
    }

    private final class NoRedirect: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
        func urlSession(_ session: URLSession, task: URLSessionTask,
                        willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest,
                        completionHandler: @escaping (URLRequest?) -> Void) {
            completionHandler(nil)
        }
    }

    public static func open(file: URL, endpoint: URL, game: String,
                            installationToken: String) async throws -> ProtectedDataSession {
        return try await open(file: file, endpoint: endpoint, game: game,
                              installationToken: installationToken, configuration: .ephemeral)
    }

    // Internal configuration injection is used only by the native synthetic test.
    static func open(file: URL, endpoint: URL, game: String, installationToken: String,
                     configuration: URLSessionConfiguration) async throws -> ProtectedDataSession {
        guard endpoint.scheme?.lowercased() == "https",
              endpoint.host != nil, endpoint.user == nil, endpoint.password == nil,
              endpoint.query == nil, endpoint.fragment == nil else { throw Failure.badEndpoint }
        let id = try unauthenticatedPackageID(file)
        var request = URLRequest(url: endpoint.appendingPathComponent("data-key"))
        request.httpMethod = "POST"
        request.timeoutInterval = 15
        request.cachePolicy = .reloadIgnoringLocalCacheData
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(RequestBody(game: game, installationToken: installationToken, packageId: id))
        let config = configuration
        config.urlCache = nil
        config.httpCookieStorage = nil
        config.timeoutIntervalForResource = 20
        let session = URLSession(configuration: config, delegate: NoRedirect(), delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else { throw Failure.forbidden }
        guard data.count <= 4096 else { throw Failure.invalidResponse }
        let reply = try JSONDecoder().decode(Reply.self, from: data)
        guard reply.allowed && reply.packageId == id, let key = decodeHex(reply.keyHex), key.count == 32
        else { throw Failure.invalidResponse }
        let expiration = Date(timeIntervalSince1970: TimeInterval(reply.expiresAt))
        guard expiration > Date(), expiration.timeIntervalSinceNow <= 310 else { throw Failure.invalidResponse }
        let reader = try ProtectedDataReader(url: file, keyData: key)
        guard reader.packageID == id else { throw Failure.invalidResponse }
        return ProtectedDataSession(reader: reader, expiresAt: expiration)
    }

    public func read(offset: UInt64, count: Int) throws -> Data {
        guard isValid else { throw Failure.expired }
        return try reader.read(offset: offset, count: count)
    }

    private static func unauthenticatedPackageID(_ file: URL) throws -> String {
        let h = try FileHandle(forReadingFrom: file)
        defer { try? h.close() }
        guard let bytes = try h.read(upToCount: 44), bytes.count == 44,
              bytes.prefix(8) == Data([78,88,68,65,84,65,49,0])
        else { throw Failure.malformedPackage }
        return bytes[20..<36].map { String(format: "%02x", $0) }.joined()
    }

    private static func decodeHex(_ s: String) -> Data? {
        let chars = Array(s.utf8)
        guard chars.count == 64 else { return nil }
        func digit(_ c: UInt8) -> UInt8? {
            if c >= 48 && c <= 57 { return c-48 }
            if c >= 97 && c <= 102 { return c-87 }
            return nil
        }
        var result = Data()
        for i in stride(from: 0, to: chars.count, by: 2) {
            guard let hi = digit(chars[i]), let lo = digit(chars[i+1]) else { return nil }
            result.append(hi*16+lo)
        }
        return result
    }
}
