import Foundation
@main struct OfflineLicenseTest {
    struct Fixture: Decodable { let receipt:String;let publicKey:String;let appID:String;let installationToken:String;let time:Int64 }
    static func main() throws {
        let f=try JSONDecoder().decode(Fixture.self,from:Data(contentsOf:URL(fileURLWithPath:CommandLine.arguments[1])))
        let pub=OfflineLicenseVerifier.decodeBase64URL(f.publicKey)!
        func verify(_ receipt:String,_ app:String,_ token:String,_ now:Int64)throws->OfflineLicenseClaims {
            try OfflineLicenseVerifier.verify(receipt,appID:app,installationToken:token,publicKey:pub,now:now)
        }
        let c=try verify(f.receipt,f.appID,f.installationToken,f.time)
        precondition(c.expiresAt==f.time+86400)
        print("PASS: real WebCrypto signature verifies in Apple CryptoKit, exact 24-hour lease")
        func denied(_ run:() throws->Void) {
            do {try run();fatalError("Unexpected authorization")}catch{}
        }
        denied{_=try verify(f.receipt,"other",f.installationToken,f.time)}
        denied{_=try verify(f.receipt,f.appID,String(repeating:"b",count:64),f.time)}
        denied{_=try verify(f.receipt,f.appID,f.installationToken,f.time+86400)}
        denied{_=try verify(f.receipt,f.appID,f.installationToken,f.time-120)}
        denied{_=try verify(f.receipt+"A",f.appID,f.installationToken,f.time)}
        let estimate=try OfflineLicenseVerifier.effectiveTime(previous:f.time,previousUptime:100,wall:f.time+20,uptime:120)
        precondition(estimate==f.time+20)
        denied{_=try OfflineLicenseVerifier.effectiveTime(previous:f.time,previousUptime:100,wall:f.time-100,uptime:101)}
        print("PASS: wrong app, wrong installation, expired/tampered/future receipt and clock rollback denied")
    }
}
