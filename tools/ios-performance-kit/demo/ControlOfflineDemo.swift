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

struct DemoView: View {
    @StateObject private var access = DemoAccess()
    @StateObject private var profiles = ControlProfileStore()
    @State private var last = "Ready"
    @State private var knob = CGSize.zero
    @State private var editor = false
    @State private var editing = false
    @State private var livePositions: [String:ControlPoint] = [:]
    @Environment(\.scenePhase) private var scenePhase
    private let timer = Timer.publish(every: 3, on: .main, in: .common).autoconnect()

    private func art(_ name: String) -> some View {
        ControlArtwork(name:name,theme:profiles.active.theme,imported:profiles.images[name])
    }
    private func diameter(_ name: String, width: CGFloat, height: CGFloat) -> CGFloat {
        let base: CGFloat
        if name=="STICK" {base=min(142,height*0.49,width*0.24)}
        else if ["ZL","L","ZR","R"].contains(name) {base=min(56,height*0.22,width*0.091)}
        else {base=min(75,height*0.24,width*0.12)}
        return min(max(40,base*CGFloat(profiles.active.multiplier(name))),width,height)
    }
    private func center(_ name: String, width: CGFloat, height: CGFloat, size: CGFloat) -> ControlPoint {
        (livePositions[name] ?? profiles.active.point(name))
            .center(width:Double(width),height:Double(height),diameter:Double(size))
    }
    private func placement(_ name: String, width: CGFloat, height: CGFloat, size: CGFloat) -> some Gesture {
        DragGesture(minimumDistance:0,coordinateSpace:.named("control-canvas"))
            .onChanged {value in
                guard editing,width>0,height>0 else{return}
                let original=profiles.active.point(name).center(width:Double(width),height:Double(height),diameter:Double(size))
                livePositions[name]=ControlPoint(x:(original.x+Double(value.translation.width))/Double(width),
                                                 y:(original.y+Double(value.translation.height))/Double(height)).sanitized()
            }
            .onEnded { _ in
                if editing,let point=livePositions[name] {
                    // Save the clamped visible center, not an invisible location outside the canvas.
                    let c=point.center(width:Double(width),height:Double(height),diameter:Double(size))
                    profiles.update { $0.positions[name]=ControlPoint(x:c.x/Double(width),y:c.y/Double(height)) }
                }
                livePositions.removeValue(forKey:name)
            }
    }
    @ViewBuilder private func button(_ name: String, width: CGFloat, height: CGFloat) -> some View {
        let size=diameter(name,width:width,height:height)
        let c=center(name,width:width,height:height,size:size)
        if editing {
            art(name).frame(width:size,height:size)
                .overlay(Circle().strokeBorder(Color.white.opacity(0.55),style:StrokeStyle(lineWidth:1,dash:[3,3])))
                .contentShape(Circle()).gesture(placement(name,width:width,height:height,size:size))
                .accessibilityLabel("ย้ายปุ่ม "+name).position(x:CGFloat(c.x),y:CGFloat(c.y))
        } else {
            Button {if access.enabled {last=name+" pressed"}} label: {
                art(name).frame(width:size,height:size).contentShape(Circle())
            }
            .buttonStyle(.plain).accessibilityLabel(name).position(x:CGFloat(c.x),y:CGFloat(c.y))
        }
    }
    private func stickArtwork(size: CGFloat) -> some View {
        ZStack {
            art("STICK_RING").frame(width:size,height:size)
            art("STICK_KNOB").frame(width:size*0.58,height:size*0.58).offset(editing ? .zero : knob)
        }.frame(width:size,height:size).contentShape(Circle())
    }
    @ViewBuilder private func joystick(width: CGFloat, height: CGFloat) -> some View {
        let size=diameter("STICK",width:width,height:height)
        let c=center("STICK",width:width,height:height,size:size)
        if editing {
            stickArtwork(size:size)
                .overlay(Circle().strokeBorder(Color.white.opacity(0.55),style:StrokeStyle(lineWidth:1,dash:[3,3])))
                .gesture(placement("STICK",width:width,height:height,size:size))
                .accessibilityLabel("ย้ายจอย").position(x:CGFloat(c.x),y:CGFloat(c.y))
        } else {
            stickArtwork(size:size)
                .gesture(DragGesture(minimumDistance:0).onChanged { value in
                    guard access.enabled else {return}
                    let dx=value.location.x-size/2,dy=value.location.y-size/2
                    let length=max(1,sqrt(dx*dx+dy*dy)),limit=size*0.30
                    let factor=min(1,limit/length)
                    knob=CGSize(width:dx*factor,height:dy*factor)
                    last="Joystick \(Int(knob.width)), \(Int(knob.height))"
                }.onEnded { _ in knob = .zero; if access.enabled {last="Joystick released"} })
                .accessibilityLabel("Joystick").position(x:CGFloat(c.x),y:CGFloat(c.y))
        }
    }
    var body: some View {
        ZStack {
            LinearGradient(colors:[Color(red:0.10,green:0.15,blue:0.22),Color(red:0.23,green:0.20,blue:0.18)],
                           startPoint:.topTrailing,endPoint:.bottomLeading)
            VStack(spacing:5) {
                Text("EMBER ENERGY · ORIGINAL CONTROL TEST").font(.headline)
                Text(access.message).font(.footnote).foregroundStyle(access.enabled ? .mint : .orange)
                    .lineLimit(1).minimumScaleFactor(0.75)
                if editing {
                    HStack(spacing:10) {
                        Text("ลากปุ่มไปตำแหน่งที่ต้องการ · โหมดจัดวางเท่านั้น").font(.caption)
                        Button("เสร็จสิ้น") {editing=false;livePositions.removeAll()}.buttonStyle(.borderedProminent)
                    }
                } else {
                    HStack(spacing:7) {
                        Button("Activate fixture") { access.activate() }
                        Button("Check offline") { access.offline() }
                        Button("Test expiry") { access.expiryTest() }
                        Button("Revoke test") { access.revoke() }
                        Button {editor=true} label:{Label("ปรับปุ่ม",systemImage:"slider.horizontal.3")}
                            .tint(.cyan)
                    }
                    .font(.caption).buttonStyle(.bordered).tint(.white)
                    .lineLimit(1).minimumScaleFactor(0.8)
                }
                GeometryReader { geo in
                    let w=geo.size.width,h=geo.size.height
                    ZStack {
                        Circle().strokeBorder(.white.opacity(0.08),lineWidth:2)
                            .frame(width:min(h*0.90,w*0.60)).position(x:w*0.5,y:h*0.5)
                        Group {
                            ForEach(ControlProfile.layoutSlots.filter{$0 != "STICK"},id:\.self) {name in
                                button(name,width:w,height:h)
                            }
                            joystick(width:w,height:h)
                        }
                        .allowsHitTesting(access.enabled || editing)
                        .opacity(editing ? max(0.55,profiles.active.opacity) : profiles.active.opacity*(access.enabled ? 1 : 0.35))
                    }.coordinateSpace(name:"control-canvas")
                }
                HStack(spacing:8) {
                    Text(profiles.active.name+" · "+profiles.active.theme.title).font(.caption).lineLimit(1)
                    Spacer()
                    Text(editing ? "บันทึกตำแหน่งอัตโนมัติ" : (access.enabled ? last : "Controls locked"))
                        .font(.callout.weight(.semibold)).lineLimit(1)
                }.padding(.horizontal,12)
            }.padding(.vertical,8)
        }
        .foregroundStyle(.white)
        .preferredColorScheme(.dark)
        .sheet(isPresented:$editor) {
            ControlThemeEditor(store:profiles,beginPlacement:{knob = .zero;livePositions.removeAll();editing=true})
                .preferredColorScheme(.dark)
        }
        .onReceive(timer) { _ in access.checkWhileActive() }
        .onChange(of: scenePhase) { _, phase in if phase == .active { access.checkWhileActive() } }
        .onChange(of: access.enabled) { _, enabled in if !enabled {knob = .zero} }
    }
}

@main struct ControlOfflineDemo: App {
    var body: some Scene { WindowGroup { DemoView() } }
}
