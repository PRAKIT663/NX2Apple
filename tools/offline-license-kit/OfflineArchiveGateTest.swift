import Foundation
import CryptoKit

@main struct OfflineArchiveGateTest {
    static func require(_ result:@autoclosure()->Bool,_ name:String) {
        guard result() else{fatalError("FAIL: "+name)}
        print("PASS · "+name)
    }
    static func b64(_ bytes:Data)->String {
        bytes.base64EncodedString().replacingOccurrences(of:"+",with:"-")
            .replacingOccurrences(of:"/",with:"_").replacingOccurrences(of:"=",with:"")
    }
    @MainActor static func main()throws {
        let file=URL(fileURLWithPath:CommandLine.arguments[1])
        let app="generic-control-demo",token=String(repeating:"a",count:64)
        let hash=try OfflineLicenseVerifier.installationHash(token)
        let key=P256.Signing.PrivateKey(), pin=key.publicKey.x963Representation
        let initial:Int64=1_800_000_000
        var now=initial,receipt:String?=nil,keyCalls=0
        var grantedUntil=initial+300
        var wrongPackage=false,wrongKey=false
        let claims=OfflineLicenseClaims(v:1,appID:app,installationHash:hash,issuedAt:initial,expiresAt:initial+86_400)
        let payload="NXOL1."+b64(try JSONEncoder().encode(claims))
        let signed=payload+"."+b64(try key.signature(for:Data(payload.utf8)).rawRepresentation)
        let gate=OfflineArchiveGate(file:file,packageID:OriginalOfflineArchiveFixture.packageID,
            authorize:{
                guard let receipt else{throw OfflineLicenseError.connectionRequired}
                return try OfflineLicenseVerifier.verify(receipt,appID:app,installationToken:token,publicKey:pin,now:now)
            },grant:{c,p in
                keyCalls+=1
                return OfflineArchiveKeyGrant(keyData:wrongKey ? Data(repeating:255,count:32):Data((0..<32).map{UInt8($0)}),
                    packageID:wrongPackage ? "different-package":p,appID:c.appID,
                    installationHash:c.installationHash,expiresAt:grantedUntil)
            },clock:{now})
        func denied()->Bool {(try? OriginalOfflineArchiveFixture.read(gate))==nil}
        require(denied() && keyCalls==0,"locked before signed authorization; no key requested")
        receipt=signed
        try OriginalOfflineArchiveFixture.read(gate)
        require(keyCalls==1,"signed receipt opens and authenticates original encrypted bytes")
        try OriginalOfflineArchiveFixture.read(gate)
        require(keyCalls==1,"authorized reads reuse bounded in-memory reader")
        now=initial+301
        require(denied(),"shorter key grant expires even though 24h receipt remains valid")
        grantedUntil=initial+86_400
        wrongPackage=true
        require(denied(),"wrong package grant rejected")
        wrongPackage=false;wrongKey=true
        require(denied(),"wrong AES key rejected by archive authentication")
        wrongKey=false
        try OriginalOfflineArchiveFixture.read(gate)
        receipt=nil
        let calls=keyCalls
        require(denied() && keyCalls==calls,"revocation denies cached reader without requesting a key")
        receipt=signed
        try OriginalOfflineArchiveFixture.read(gate)
        now=initial+86_400
        let before=keyCalls
        require(denied() && keyCalls==before,"receipt expiry denies subsequent real archive reads")
        print("PASS: integrated signed offline receipt and original authenticated archive")
    }
}
