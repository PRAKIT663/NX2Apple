import SwiftUI
import Foundation
import Security
import Network

/// App-only licensing. A build may be unconfigured (the standalone library is
/// available), or configured with an authorized issuer's HTTPS URL/public key.
/// No synthetic signer, private key, or data key is bundled in this app.
@MainActor final class ShellOfflineAccess: ObservableObject {
    enum State:Equatable { case unconfigured, locked, online, offline }
    @Published private(set) var state:State = .locked
    @Published private(set) var expiresAt:Int64?
    @Published private(set) var busy=false
    private var client:OfflineLicenseClient?
    private var monitor:NWPathMonitor?
    private var wasOnline=false
    private var started=false
    var canUseLibrary:Bool { state == .unconfigured || state == .online || state == .offline }
    var label:String {
        switch state {
        case .unconfigured:return "ยังไม่ได้ตั้งค่าผู้ให้สิทธิ์ · โปรแกรมทั่วไปใช้งานออฟไลน์ได้"
        case .locked:return "ยังไม่มีสิทธิ์ที่ตรวจสอบได้"
        case .online:return "ตรวจสิทธิ์ออนไลน์แล้ว"
        case .offline:return "สิทธิ์ออฟไลน์ที่ลงนามแล้ว"
        }
    }
    init() {
        let info=Bundle.main.infoDictionary ?? [:]
        let endpoint=(info["NXOfflineEndpoint"] as? String ?? "").trimmingCharacters(in:.whitespacesAndNewlines)
        let pin=(info["NXOfflinePublicKey"] as? String ?? "").trimmingCharacters(in:.whitespacesAndNewlines)
        if endpoint.isEmpty && pin.isEmpty {state = .unconfigured;return}
        guard let url=URL(string:endpoint),let key=Data(base64Encoded:pin) else{return}
        do {
            client=try OfflineLicenseClient(endpoint:url,appID:"nx2apple-shell",installationToken:Self.installationToken(),publicKey:key)
            if let expiry=try? client?.checkLocalExpiry() {expiresAt=expiry;state = .offline}
        } catch {state = .locked}
    }
    private static func installationToken() throws -> String {
        let query:[String:Any]=[kSecClass as String:kSecClassGenericPassword,
            kSecAttrService as String:"org.runtime.nx2apple-shell.identity",kSecAttrAccount as String:"installation",
            kSecAttrSynchronizable as String:false]
        var read=query;read[kSecReturnData as String]=true;read[kSecMatchLimit as String]=kSecMatchLimitOne
        var value:CFTypeRef?
        let status=SecItemCopyMatching(read as CFDictionary,&value)
        if status==errSecSuccess,let data=value as? Data,let token=String(data:data,encoding:.utf8),token.count==64 {return token}
        guard status==errSecItemNotFound else{throw OfflineLicenseError.storage}
        var bytes=[UInt8](repeating:0,count:32)
        guard bytes.withUnsafeMutableBytes({SecRandomCopyBytes(kSecRandomDefault,32,$0.baseAddress!)})==errSecSuccess else{throw OfflineLicenseError.storage}
        let token=bytes.map{String(format:"%02x",$0)}.joined()
        var add=query;add[kSecValueData as String]=Data(token.utf8)
        add[kSecAttrAccessible as String]=kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        guard SecItemAdd(add as CFDictionary,nil)==errSecSuccess else{throw OfflineLicenseError.storage}
        return token
    }
    func begin() {
        guard !started else{return};started=true
        guard client != nil else{return}
        let watcher=NWPathMonitor();monitor=watcher
        watcher.pathUpdateHandler={[weak self] path in
            let online=path.status == .satisfied
            Task { @MainActor [weak self] in
                guard let self else{return}
                let becameOnline=online && !self.wasOnline;self.wasOnline=online
                if becameOnline {await self.refresh()}
            }
        }
        watcher.start(queue:DispatchQueue(label:"nx2apple-shell-offline-path"))
        Task {await refresh()}
    }
    func refresh() async {
        guard let client,!busy else{return}
        busy=true;defer{busy=false}
        do {
            let access=try await client.check();expiresAt=access.expiresAt
            state=access.mode == .online ? .online:.offline
        } catch {state = .locked;expiresAt=nil}
    }
    func tick() {
        guard state == .online || state == .offline,let client else{return}
        do {expiresAt=try client.checkLocalExpiry()}
        catch {state = .locked;expiresAt=nil}
    }
    deinit {monitor?.cancel()}
}
