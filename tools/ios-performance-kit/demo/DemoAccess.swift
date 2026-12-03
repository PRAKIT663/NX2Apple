import SwiftUI
import Foundation
import CryptoKit

// Original test fixture. No production endpoint, key, game executable or data.
@MainActor final class DemoAccess: ObservableObject {
    @Published private(set) var enabled = false
    @Published private(set) var message = "Locked · activate the local test fixture first"
    private var cache: OfflineLicenseCache?
    private var receipt: String?
    private var publicKey: Data?
    private var expiry: Int64?
    var activeExpiry: Int64? {enabled ? expiry : nil}
    private let appID = "generic-control-demo"
    private let token = String(repeating: "a", count: 64) // public, synthetic fixture only
    private let defaults = UserDefaults.standard
    private let fixturePinKey = "demo-public-pin"
    private let fixtureReceiptKey = "demo-signed-receipt"
    init() {
        guard let pin = defaults.data(forKey: fixturePinKey),
              let signed = defaults.string(forKey: fixtureReceiptKey) else { return }
        do {
            let saved = try OfflineLicenseCache(appID: appID, installationToken: token, publicKey: pin)
            let claims = try saved.validateOffline()
            cache = saved
            publicKey = pin
            receipt = signed
            expiry = claims.expiresAt
            enabled = true
            message = "PASS · cached test access restored after relaunch"
        } catch { message = "LOCKED · activate a fresh test fixture" }
    }
    private func b64(_ data: Data) -> String {
        data.base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }
    func activate() {
        do {
            try cache?.invalidate()
            let key = P256.Signing.PrivateKey()
            let now = Int64(Date().timeIntervalSince1970)
            let claims = OfflineLicenseClaims(v: 1, appID: appID,
                installationHash: try OfflineLicenseVerifier.installationHash(token),
                issuedAt: now, expiresAt: now + 86_400)
            let payload = "NXOL1." + b64(try JSONEncoder().encode(claims))
            let signed = payload + "." + b64(try key.signature(for: Data(payload.utf8)).rawRepresentation)
            let pin = key.publicKey.x963Representation
            let next = try OfflineLicenseCache(appID: appID, installationToken: token, publicKey: pin)
            _ = try next.acceptOnline(signed)
            cache = next
            receipt = signed
            publicKey = pin
            expiry = claims.expiresAt
            defaults.set(pin, forKey: fixturePinKey)
            defaults.set(signed, forKey: fixtureReceiptKey)
            enabled = true
            message = "PASS · signed test access cached for 24 h"
        } catch {
            enabled = false
            message = "FAIL · test activation/cache: \(error)"
        }
    }
    func offline() {
        do {
            guard let cache else { throw OfflineLicenseError.connectionRequired }
            let claims = try cache.validateOffline()
            enabled = true
            let hours = max(0, Double(claims.expiresAt - Int64(Date().timeIntervalSince1970)) / 3600)
            message = String(format: "PASS · offline receipt valid · %.1f h remaining", hours)
        } catch {
            enabled = false
            message = "LOCKED · no valid offline receipt"
        }
    }
    func expiryTest() {
        guard let receipt, let publicKey, let expiry else { message = "Activate test first"; return }
        do {
            _ = try OfflineLicenseVerifier.verify(receipt, appID: appID, installationToken: token,
                                                   publicKey: publicKey, now: expiry)
            message = "FAIL · expired test receipt accepted"
            enabled = false
        } catch OfflineLicenseError.expired {
            message = "PASS · expired test receipt denied"
        } catch {
            message = "FAIL · unexpected expiry result"
            enabled = false
        }
    }
    func revoke() {
        enabled = false
        guard let cache else {message = "LOCKED · no cached receipt"; return}
        do { try cache.invalidate() }
        catch { message = "FAIL · cache deletion failed"; return }
        defaults.removeObject(forKey: fixturePinKey)
        defaults.removeObject(forKey: fixtureReceiptKey)
        do {
            _ = try cache.validateOffline()
            message = "FAIL · revoked cache accepted"
        } catch OfflineLicenseError.connectionRequired {
            message = "PASS · simulated revocation removed access"
        } catch {
            message = "FAIL · unexpected cache result"
        }
        self.cache = nil
        receipt = nil
        publicKey = nil
        expiry = nil
    }
    func checkWhileActive() {
        guard enabled else {return}
        do {
            guard let cache else {throw OfflineLicenseError.connectionRequired}
            _ = try cache.validateOffline()
        } catch {
            enabled = false
            message = "LOCKED · offline access expired or unavailable"
        }
    }
}
