import Foundation
import CryptoKit
import Security

public enum OfflineLicenseError: Error {
    case invalid, expired, clock, storage, serverDenied, connectionRequired
}
public struct OfflineLicenseClaims: Codable {
    let v: Int
    public let appID: String
    public let installationHash: String
    public let issuedAt: Int64
    public let expiresAt: Int64
}
public enum OfflineLicenseVerifier {
    public static func decodeBase64URL(_ value: String) -> Data? {
        guard !value.isEmpty,value.count<=4096,
              value.utf8.allSatisfy({(48...57).contains($0)||(65...90).contains($0)||(97...122).contains($0)||$0==45||$0==95})
        else{return nil}
        let s=value.replacingOccurrences(of:"-",with:"+").replacingOccurrences(of:"_",with:"/")
        return Data(base64Encoded:s+String(repeating:"=",count:(4-s.count%4)%4))
    }
    static func installationHash(_ token: String) throws -> String {
        guard token.utf8.count==64,token.utf8.allSatisfy({(48...57).contains($0)||(97...102).contains($0)})
        else {throw OfflineLicenseError.invalid}
        return SHA256.hash(data:Data(token.utf8)).map{String(format:"%02x",$0)}.joined()
    }
    public static func verify(_ receipt: String, appID: String, installationToken: String,
                              publicKey: Data, now: Int64) throws -> OfflineLicenseClaims {
        guard receipt.utf8.count<=4096,publicKey.count==65,now>0,
            appID.range(of:"^[a-z0-9-]{1,64}$",options:.regularExpression) != nil
        else {throw OfflineLicenseError.invalid}
        let parts=receipt.split(separator:".",omittingEmptySubsequences:false)
        guard parts.count==3,parts[0]=="NXOL1",
              let payload=decodeBase64URL(String(parts[1])),
              let sig=decodeBase64URL(String(parts[2])),sig.count==64
        else{throw OfflineLicenseError.invalid}
        let key=try P256.Signing.PublicKey(x963Representation:publicKey)
        let signature=try P256.Signing.ECDSASignature(rawRepresentation:sig)
        let signed=Data(("NXOL1."+String(parts[1])).utf8)
        guard key.isValidSignature(signature,for:signed) else {throw OfflineLicenseError.invalid}
        let c=try JSONDecoder().decode(OfflineLicenseClaims.self,from:payload)
        guard c.v==1,c.appID==appID,c.installationHash == (try installationHash(installationToken)),
              c.issuedAt>0,c.expiresAt>c.issuedAt,c.expiresAt-c.issuedAt==86400
        else{throw OfflineLicenseError.invalid}
        // A signed receipt cannot be accepted significantly before server issue time.
        guard c.issuedAt <= now || c.issuedAt-now<=60 else{throw OfflineLicenseError.clock}
        guard now<c.expiresAt else{throw OfflineLicenseError.expired}
        return c
    }
    /// A conservative monotonic time floor within a boot; wall clock is still
    /// needed across reboot. This is not proof against a modified OS/client.
    public static func effectiveTime(previous: Int64, previousUptime: Double,
                                    wall: Int64, uptime: Double) throws -> Int64 {
        guard previous>0,wall>0,uptime.isFinite,previousUptime.isFinite,uptime>=0,previousUptime>=0
        else{throw OfflineLicenseError.clock}
        let elapsed=uptime>=previousUptime ? uptime-previousUptime : 0
        guard elapsed<1_000_000_000,previous<Int64.max-1_000_000_000 else{throw OfflineLicenseError.clock}
        let floor=previous+Int64(elapsed.rounded(.down))
        if wall<floor && floor-wall>60 {throw OfflineLicenseError.clock}
        return max(wall,floor)
    }
}

/// Cache only the signed authorization, not data encryption keys.
/// The caller supplies the existing installation token; do not regenerate
/// it on a routine update and never bundle one inside the application.
@MainActor public final class OfflineLicenseCache {
    private struct Record: Codable { let receipt: String; let observed: Int64; let uptime: Double }
    private let appID: String, installationToken: String, account: String, publicKey: Data
    public init(appID: String, installationToken: String, publicKey: Data) throws {
        guard appID.range(of:"^[a-z0-9-]{1,64}$",options:.regularExpression) != nil, publicKey.count==65
        else{throw OfflineLicenseError.invalid}
        self.appID=appID;self.installationToken=installationToken;self.publicKey=publicKey
        self.account=try OfflineLicenseVerifier.installationHash(installationToken)
        _=try P256.Signing.PublicKey(x963Representation:publicKey)
    }
    private var query: [String:Any] {
        [kSecClass as String:kSecClassGenericPassword,
         kSecAttrService as String:"org.runtime.offline-license."+appID,
         kSecAttrAccount as String:account,kSecAttrSynchronizable as String:false]
    }
    private func read() throws -> Record? {
        var q=query; q[kSecReturnData as String]=true;q[kSecMatchLimit as String]=kSecMatchLimitOne
        var item:CFTypeRef?
        let status=SecItemCopyMatching(q as CFDictionary,&item)
        if status==errSecItemNotFound{return nil}
        guard status==errSecSuccess,let data=item as? Data,data.count<=8192 else{throw OfflineLicenseError.storage}
        return try JSONDecoder().decode(Record.self,from:data)
    }
    private func save(_ record: Record) throws {
        let data=try JSONEncoder().encode(record)
        let attrs:[String:Any]=[kSecValueData as String:data,
            kSecAttrAccessible as String:kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly]
        let status=SecItemUpdate(query as CFDictionary,attrs as CFDictionary)
        if status==errSecSuccess{return}
        guard status==errSecItemNotFound else{throw OfflineLicenseError.storage}
        var q=query;attrs.forEach{q[$0.key]=$0.value}
        guard SecItemAdd(q as CFDictionary,nil)==errSecSuccess else{throw OfflineLicenseError.storage}
    }
    public func invalidate() throws {
        let status=SecItemDelete(query as CFDictionary)
        guard status==errSecSuccess||status==errSecItemNotFound else{throw OfflineLicenseError.storage}
    }
    public func acceptOnline(_ receipt: String) throws -> OfflineLicenseClaims {
        let now=Int64(Date().timeIntervalSince1970)
        let c=try OfflineLicenseVerifier.verify(receipt,appID:appID,installationToken:installationToken,publicKey:publicKey,now:now)
        let floor=max(now,c.issuedAt)
        try save(Record(receipt:receipt,observed:floor,uptime:ProcessInfo.processInfo.systemUptime))
        return c
    }
    public func validateOffline() throws -> OfflineLicenseClaims {
        guard let record=try read() else{throw OfflineLicenseError.connectionRequired}
        let uptime=ProcessInfo.processInfo.systemUptime
        let now=try OfflineLicenseVerifier.effectiveTime(previous:record.observed,previousUptime:record.uptime,
                    wall:Int64(Date().timeIntervalSince1970),uptime:uptime)
        let c=try OfflineLicenseVerifier.verify(record.receipt,appID:appID,installationToken:installationToken,publicKey:publicKey,now:now)
        try save(Record(receipt:record.receipt,observed:now,uptime:uptime))
        return c
    }
}

/// Always try the authorized server first. Only specific connectivity errors
/// can fall back to an unexpired signed cached receipt; 401/403 cannot.
@MainActor public final class OfflineLicenseClient {
    public enum Mode { case online, offline }
    public struct Access { public let mode: Mode; public let expiresAt: Int64 }
    private struct Body: Encodable { let appID: String; let installationToken: String }
    private struct Response: Decodable { let receipt: String }
    private final class NoRedirect: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
        func urlSession(_ session: URLSession,task: URLSessionTask,willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest,completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    }
    private let endpoint: URL, body: Body, cache: OfflineLicenseCache
    public init(endpoint: URL, appID: String, installationToken: String, publicKey: Data) throws {
        guard endpoint.scheme=="https",endpoint.host != nil,endpoint.user==nil,endpoint.password==nil,
              endpoint.query==nil,endpoint.fragment==nil else{throw OfflineLicenseError.invalid}
        self.endpoint=endpoint;body=Body(appID:appID,installationToken:installationToken)
        cache=try OfflineLicenseCache(appID:appID,installationToken:installationToken,publicKey:publicKey)
    }
    public func check() async throws -> Access {
        var request=URLRequest(url:endpoint.appendingPathComponent("offline-lease"))
        request.httpMethod="POST";request.timeoutInterval=10
        request.setValue("application/json",forHTTPHeaderField:"Content-Type")
        request.httpBody=try JSONEncoder().encode(body)
        let session=URLSession(configuration:.ephemeral,delegate:NoRedirect(),delegateQueue:nil)
        defer{session.finishTasksAndInvalidate()}
        do {
            let (data,response)=try await session.data(for:request)
            guard let http=response as? HTTPURLResponse else{throw OfflineLicenseError.invalid}
            if http.statusCode==401||http.statusCode==403 {
                try cache.invalidate()
                throw OfflineLicenseError.serverDenied
            }
            guard http.statusCode==200,data.count<=8192 else{throw OfflineLicenseError.connectionRequired}
            let claims=try cache.acceptOnline(JSONDecoder().decode(Response.self,from:data).receipt)
            return Access(mode:.online,expiresAt:claims.expiresAt)
        } catch let e as URLError where [.notConnectedToInternet,.networkConnectionLost,.timedOut,.cannotFindHost,.cannotConnectToHost].contains(e.code) {
            let claims=try cache.validateOffline()
            return Access(mode:.offline,expiresAt:claims.expiresAt)
        }
    }
    public func checkLocalExpiry() throws -> Int64 {try cache.validateOffline().expiresAt}
    public func invalidate() throws {try cache.invalidate()}
}
