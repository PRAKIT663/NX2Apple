import Foundation

/// Original public test fixture reused byte-for-byte from the earlier
/// archive device test. No production key, server or game content.
@MainActor enum OriginalOfflineArchiveFixture {
    static let packageID="dd129698df5110e97ec1377b05bfd685"
    static let expected=Data("original archive payload".utf8)
    enum Failure:Error {case missingFixture,wrongPayload}
    static func makeGate(file:URL,authorize:@escaping () throws->OfflineLicenseClaims,
                         clock:@escaping ()->Int64={Int64(Date().timeIntervalSince1970)}) -> OfflineArchiveGate {
        OfflineArchiveGate(file:file,packageID:packageID,authorize:authorize,grant:{claims,package in
            // Public test key only. Never use this fixture provider for real data.
            OfflineArchiveKeyGrant(keyData:Data((0..<32).map{UInt8($0)}),packageID:package,
                appID:claims.appID,installationHash:claims.installationHash,expiresAt:claims.expiresAt)
        },clock:clock)
    }
    static func file()throws->URL {
        guard let f=Bundle.main.url(forResource:"archive.img",withExtension:"nxdata",subdirectory:"Fixture/data") else{
            throw Failure.missingFixture
        }
        return f
    }
    static func read(_ gate:OfflineArchiveGate)throws {
        let bytes=try gate.read(offset:32,count:expected.count)
        guard bytes==expected else{throw Failure.wrongPayload}
    }
}
