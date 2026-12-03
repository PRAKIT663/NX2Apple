import Foundation

/// Returned only by the app's authorized, package-bound key provider.
/// This type never extends an online data-key lease to match an offline receipt.
/// The provider must enforce its own authorization and authenticated expiry.
public struct OfflineArchiveKeyGrant {
    public let keyData:Data
    public let packageID:String
    public let appID:String
    public let installationHash:String
    public let expiresAt:Int64
    public init(keyData:Data,packageID:String,appID:String,installationHash:String,expiresAt:Int64) {
        self.keyData=keyData;self.packageID=packageID;self.appID=appID
        self.installationHash=installationHash;self.expiresAt=expiresAt
    }
}

/// Serialized, fail-closed reader for an app's own encrypted archive.
///
/// The authorize callback must validate the signed receipt (including local
/// expiry and revocation). The grant callback must enforce entitlement for
/// the exact package. A valid offline receipt alone is NOT a decryption key.
/// This class does not persist keys or widen an existing key grant.
@MainActor public final class OfflineArchiveGate {
    public enum Failure:Error {case invalidGrant,wrongPackage,expired}
    private struct ActiveGrant:Equatable {
        let appID:String,installationHash:String
        let receiptIssuedAt:Int64,receiptExpiresAt:Int64,keyExpiresAt:Int64
        let monotonicDeadline:TimeInterval
    }
    private let file:URL,packageID:String
    private let authorize:() throws->OfflineLicenseClaims
    private let grant:(OfflineLicenseClaims,String) throws->OfflineArchiveKeyGrant
    private let clock:()->Int64
    private let uptime:()->TimeInterval
    private var reader:ProtectedDataReader?
    private var active:ActiveGrant?
    public init(file:URL,packageID:String,
                authorize:@escaping () throws->OfflineLicenseClaims,
                grant:@escaping (OfflineLicenseClaims,String) throws->OfflineArchiveKeyGrant,
                clock:@escaping ()->Int64={Int64(Date().timeIntervalSince1970)},
                uptime:@escaping ()->TimeInterval={ProcessInfo.processInfo.systemUptime}) {
        self.file=file;self.packageID=packageID;self.authorize=authorize;self.grant=grant;self.clock=clock;self.uptime=uptime
    }
    /// Release the reader and its in-memory decrypted block cache.
    public func invalidate(){reader=nil;active=nil}
    public func read(offset:UInt64,count:Int)throws->Data {
        do {
            let claims=try authorize(),now=clock()
            guard now<claims.expiresAt else{throw Failure.expired}
            let matches:Bool
            if let previous=active {
                matches=reader != nil && previous.appID == claims.appID &&
                    previous.installationHash == claims.installationHash &&
                    previous.receiptIssuedAt == claims.issuedAt &&
                    previous.receiptExpiresAt == claims.expiresAt &&
                    now < previous.keyExpiresAt && uptime() < previous.monotonicDeadline
            } else {matches=false}
            if !matches {
                invalidate()
                let key=try grant(claims,packageID)
                guard key.keyData.count==32,key.packageID==packageID,key.appID==claims.appID,
                      key.installationHash==claims.installationHash,
                      key.expiresAt>now,key.expiresAt<=claims.expiresAt else {throw Failure.invalidGrant}
                let opened=try ProtectedDataReader(url:file,keyData:key.keyData)
                guard opened.packageID==packageID else{throw Failure.wrongPackage}
                reader=opened
                active=ActiveGrant(appID:claims.appID,installationHash:claims.installationHash,
                    receiptIssuedAt:claims.issuedAt,receiptExpiresAt:claims.expiresAt,keyExpiresAt:key.expiresAt,
                    monotonicDeadline:uptime()+Double(key.expiresAt-now))
            }
            // Recheck expiry after a potentially slow key acquisition.
            guard let reader,let active,clock()<min(active.receiptExpiresAt,active.keyExpiresAt),
                  uptime()<active.monotonicDeadline else{throw Failure.expired}
            let result=try reader.read(offset:offset,count:count)
            guard clock()<min(active.receiptExpiresAt,active.keyExpiresAt),uptime()<active.monotonicDeadline
            else{throw Failure.expired}
            return result
        } catch {
            invalidate()
            throw error
        }
    }
}
