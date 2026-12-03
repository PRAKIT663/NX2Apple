import SwiftUI
import UIKit
import CryptoKit

// Original test fixture. No production endpoint, key, game executable or data.
@MainActor final class DemoAccess: ObservableObject {
    @Published private(set) var enabled = false
    @Published private(set) var message = "Locked · activate the local test fixture first"
    private var cache: OfflineLicenseCache?
    private var receipt: String?
    private var publicKey: Data?
    private var expiry: Int64?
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

struct Art: View {
    let name: String
    private var image: UIImage? {
        Bundle.main.url(forResource: name, withExtension: "png", subdirectory: "Controls")
            .flatMap { UIImage(contentsOfFile: $0.path) }
    }
    var body: some View {
        if let image { Image(uiImage: image).resizable().scaledToFit() }
        else { Text(name).foregroundStyle(.white) }
    }
}

struct DemoView: View {
    @StateObject private var access = DemoAccess()
    @State private var last = "Ready"
    @State private var knob = CGSize.zero
    @Environment(\.scenePhase) private var scenePhase
    private let timer = Timer.publish(every: 3, on: .main, in: .common).autoconnect()
    private func control(_ name: String, size: CGFloat, x: CGFloat, y: CGFloat) -> some View {
        Button { last = name + " pressed" } label: {
            Art(name: name).frame(width: size, height: size)
        }
        .buttonStyle(.plain).accessibilityLabel(name).position(x: x, y: y)
    }
    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width, h = geo.size.height
            let small = min(56, h * 0.15, w * 0.09)
            let large = min(75, h * 0.20, w * 0.12)
            let stick = min(142, h * 0.35, w * 0.24)
            ZStack {
                LinearGradient(colors: [Color(red:0.10,green:0.15,blue:0.22),Color(red:0.23,green:0.20,blue:0.18)],
                               startPoint:.topTrailing,endPoint:.bottomLeading)
                // Abstract original test surface, not gameplay.
                Circle().strokeBorder(.white.opacity(0.08),lineWidth:2)
                    .frame(width:h*0.70).position(x:w*0.5,y:h*0.62)
                VStack(spacing: 5) {
                    Text("EMBER ENERGY · ORIGINAL CONTROL TEST").font(.headline)
                    Text(access.message).font(.footnote).foregroundStyle(access.enabled ? .mint : .orange)
                    HStack(spacing: 10) {
                        Button("Activate fixture") { access.activate() }
                        Button("Check offline") { access.offline() }
                        Button("Test expiry") { access.expiryTest() }
                        Button("Revoke test") { access.revoke() }
                    }
                    .font(.caption).buttonStyle(.bordered).tint(.white)
                    Spacer()
                    Text(access.enabled ? last : "Controls locked")
                        .font(.title2.weight(.semibold)).padding(.bottom, 10)
                }.padding(.top, 8)
                Group {
                    control("ZL",size:small,x:w*0.10,y:h*0.36)
                    control("L",size:small,x:w*0.10,y:h*0.52)
                    control("ZR",size:small,x:w*0.90,y:h*0.36)
                    control("R",size:small,x:w*0.90,y:h*0.52)
                    control("Y",size:large,x:w*0.78,y:h*0.55)
                    control("X",size:large,x:w*0.78-large*0.85,y:h*0.55+large*0.75)
                    control("A",size:large,x:w*0.78+large*0.85,y:h*0.55+large*0.75)
                    control("B",size:large,x:w*0.78,y:h*0.55+large*1.50)
                    ZStack {
                        Art(name:"STICK_RING").frame(width:stick,height:stick)
                        Art(name:"STICK_KNOB").frame(width:stick*0.58,height:stick*0.58).offset(knob)
                    }
                    .frame(width:stick,height:stick)
                    .contentShape(Circle())
                    .gesture(DragGesture(minimumDistance:0).onChanged { value in
                        let dx=value.location.x-stick/2,dy=value.location.y-stick/2
                        let length=max(1,sqrt(dx*dx+dy*dy)), limit=stick*0.30
                        let factor=min(1,limit/length)
                        knob=CGSize(width:dx*factor,height:dy*factor)
                        last="Joystick \(Int(knob.width)), \(Int(knob.height))"
                    }.onEnded { _ in knob = .zero; last="Joystick released" })
                    .position(x:w*0.13,y:h*0.77)
                }
                .allowsHitTesting(access.enabled).opacity(access.enabled ? 1 : 0.35)
            }.foregroundStyle(.white)
        }
        .preferredColorScheme(.dark)
        .onReceive(timer) { _ in access.checkWhileActive() }
        .onChange(of: scenePhase) { _, phase in if phase == .active { access.checkWhileActive() } }
    }
}

@main struct ControlOfflineDemo: App {
    var body: some Scene { WindowGroup { DemoView() } }
}
