import SwiftUI
import UIKit
import CryptoKit
import GameController

// Original test fixture. No production endpoint, key, game executable or data.
@MainActor final class DemoAccess: ObservableObject {
    @Published private(set) var enabled = false
    @Published private(set) var message = "Locked · activate the local test fixture first"
    @Published private(set) var dataMessage = "Data: locked · original public test fixture"
    private var cache: OfflineLicenseCache?
    private var receipt: String?
    private var publicKey: Data?
    private var expiry: Int64?
    private var archive:OfflineArchiveGate?
    var activeExpiry: Int64? {enabled ? expiry : nil}
    private let appID = "generic-control-demo"
    private let token = String(repeating: "a", count: 64) // public, synthetic fixture only
    private let defaults = UserDefaults.standard
    private let fixturePinKey = "demo-public-pin"
    private let fixtureReceiptKey = "demo-signed-receipt"
    private func gate()throws->OfflineArchiveGate {
        if let archive {return archive}
        let gate=OriginalOfflineArchiveFixture.makeGate(file:try OriginalOfflineArchiveFixture.file(),authorize:{[weak self] in
            guard let cache=self?.cache else{throw OfflineLicenseError.connectionRequired}
            return try cache.validateOffline()
        })
        archive=gate
        return gate
    }
    private func readData()throws {
        try OriginalOfflineArchiveFixture.read(gate())
        if dataMessage != "PASS · Data authenticated" {dataMessage="PASS · Data authenticated"}
    }
    private func lockData(){archive?.invalidate();enabled=false;dataMessage="Data: locked"}
    init() {
        guard let pin = defaults.data(forKey: fixturePinKey),
              let signed = defaults.string(forKey: fixtureReceiptKey) else {
            do {
                try OriginalOfflineArchiveFixture.read(gate())
                dataMessage="FAIL · Data accessible without receipt"
            } catch OfflineLicenseError.connectionRequired {
                dataMessage="PASS · Data locked before activation"
            } catch {dataMessage="FAIL · missing or invalid test fixture"}
            return
        }
        do {
            let saved = try OfflineLicenseCache(appID: appID, installationToken: token, publicKey: pin)
            let claims = try saved.validateOffline()
            cache = saved
            publicKey = pin
            receipt = signed
            expiry = claims.expiresAt
            try readData()
            enabled = true
            message = "PASS · cached test access restored after relaunch"
        } catch {lockData();message = "LOCKED · activate a fresh test fixture"}
    }
    private func b64(_ data: Data) -> String {
        data.base64EncodedString().replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }
    func activate() {
        lockData()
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
            try readData()
            defaults.set(pin, forKey: fixturePinKey)
            defaults.set(signed, forKey: fixtureReceiptKey)
            enabled = true
            message = "PASS · signed access + Data unlocked for test"
        } catch {
            lockData();message = "FAIL · test activation/Data: \(error)"
        }
    }
    func offline() {
        do {
            guard let cache else { throw OfflineLicenseError.connectionRequired }
            let claims = try cache.validateOffline()
            try readData()
            enabled = true
            let hours = max(0, Double(claims.expiresAt - Int64(Date().timeIntervalSince1970)) / 3600)
            message = String(format: "PASS · offline access + Data · %.1f h", hours)
        } catch {
            lockData();message = "LOCKED · no valid offline receipt or Data grant"
        }
    }
    func expiryTest() {
        guard let receipt, let publicKey, let expiry else { message = "Activate test first"; return }
        do {
            // Run an isolated future-expiry test; do not change the real cached clock.
            let testGate=OriginalOfflineArchiveFixture.makeGate(file:try OriginalOfflineArchiveFixture.file(),authorize:{
                try OfflineLicenseVerifier.verify(receipt,appID:self.appID,installationToken:self.token,publicKey:publicKey,now:expiry)
            },clock:{expiry})
            try OriginalOfflineArchiveFixture.read(testGate)
            message = "FAIL · expired test receipt accepted";lockData()
        } catch OfflineLicenseError.expired {
            message = "PASS · expired test receipt and Data denied"
            dataMessage = "PASS · simulated expiry denied protected read"
        } catch {
            message = "FAIL · unexpected expiry result";lockData()
        }
    }
    func revoke() {
        lockData()
        guard let cache else {message = "LOCKED · no cached receipt"; return}
        do { try cache.invalidate() }
        catch {
            self.cache=nil;receipt=nil;publicKey=nil;expiry=nil
            defaults.removeObject(forKey:fixturePinKey);defaults.removeObject(forKey:fixtureReceiptKey)
            message="FAIL · cache deletion failed; session closed"
            return
        }
        defaults.removeObject(forKey: fixturePinKey)
        defaults.removeObject(forKey: fixtureReceiptKey)
        do {
            // Check actual read, not only the UI state.
            try OriginalOfflineArchiveFixture.read(gate())
            message = "FAIL · revoked receipt allowed Data"
        } catch OfflineLicenseError.connectionRequired {
            message = "PASS · simulated revocation removed access"
            dataMessage = "PASS · further protected Data reads denied"
        } catch {
            message = "FAIL · unexpected cache/Data result"
        }
        archive?.invalidate()
        self.cache = nil
        receipt = nil
        publicKey = nil
        expiry = nil
    }
    func checkWhileActive() {
        guard enabled else {return}
        do {try readData()}
        catch {lockData();message = "LOCKED · offline access or Data grant expired"}
    }
}

struct DemoView: View {
    @StateObject private var access = DemoAccess()
    @StateObject private var profiles = ControlProfileStore()
    @State private var last = "Ready"
    @StateObject private var diagnostics=RuntimeDiagnostics()
    @AppStorage("original-performance-mode") private var performanceMode=PerformanceMode.automatic.rawValue
    @AppStorage("original-show-diagnostics") private var showDiagnostics=true
    @State private var held:Set<String>=[]
    @State private var cameraLook=CameraLookState()
    @State private var walking=CameraWalkPosition()
    @State private var stickValue=ControlPoint(x:0,y:0)
    @State private var controllerAttached=false
    @State private var now=Int64(Date().timeIntervalSince1970)
    private var hideTouch:Bool {controllerAttached && profiles.active.input.hideWithController}
    private var displayedSlots:[String] {
        profiles.active.activeLayoutSlots.filter {!profiles.active.input.activeHidden.contains($0) && (editing || !hideTouch)}
    }
    private func clearTouch(){held=[];stickValue = .init(x:0,y:0)}
    private var performance:PerformanceMode {PerformanceMode(rawValue:performanceMode) ?? .automatic}
    private var target:PerformanceMode.Targets {
        performance.targets(ramGiB:diagnostics.ramGiB,thermal:diagnostics.thermal,lowPower:diagnostics.lowPower)
    }
    private var timeLeft:String {
        guard let exp=access.activeExpiry else{return "สิทธิ์ทดสอบ: ล็อก"}
        let seconds=max(0,exp-now)
        let text=String(format:"%02d ชม. %02d นาที",Int(seconds/3600),Int(seconds%3600/60))
        return (seconds<=3600 ? "ใกล้หมดอายุ · " : "ออฟไลน์เหลือ ")+text
    }
    private var expirySoon:Bool {access.activeExpiry.map{$0-now<=3600} ?? false}
    @State private var editor = false
    @State private var editing = false
    @State private var livePositions: [String:ControlPoint] = [:]
    @Environment(\.scenePhase) private var scenePhase
    private let timer = Timer.publish(every: 3, on: .main, in: .common).autoconnect()
    private let walkTimer=Timer.publish(every:1.0/30,on:.main,in:.common).autoconnect()

    @ViewBuilder private func art(_ name: String) -> some View {
        if name=="STICK_RING" || name=="STICK_KNOB" {
            ControlArtwork(name:name,theme:profiles.active.theme,imported:profiles.images[name])
        } else {
            StyledButtonArtwork(slot:name,profile:profiles.active,imported:profiles.images[name])
        }
    }
    private func diameter(_ name: String, width: CGFloat, height: CGFloat) -> CGFloat {
        let base: CGFloat
        if PCKeyboardOptions.slots.contains(name) {
            base=min(64,height*0.225,width*(PCKeyboardOptions.movement.contains(name) ? 0.074:0.105))
        }
        else if name=="STICK" {base=min(142,height*0.49,width*0.24)}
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
                    profiles.update { $0.setPoint(name,ControlPoint(x:c.x/Double(width),y:c.y/Double(height))) }
                }
                livePositions.removeValue(forKey:name)
            }
    }
    @ViewBuilder private func button(_ name: String, width: CGFloat, height: CGFloat) -> some View {
        let size=diameter(name,width:width,height:height)
        let c=center(name,width:width,height:height,size:size)
        if editing {
            art(name).frame(width:size,height:size)
                .overlay {
                    if PCKeyboardOptions.slots.contains(name) {
                        RoundedRectangle(cornerRadius:8).strokeBorder(Color.white.opacity(0.55),style:StrokeStyle(lineWidth:1,dash:[3,3]))
                    } else {
                        Circle().strokeBorder(Color.white.opacity(0.55),style:StrokeStyle(lineWidth:1,dash:[3,3]))
                    }
                }
                .contentShape(Rectangle()).gesture(placement(name,width:width,height:height,size:size))
                .accessibilityLabel("ย้ายปุ่ม "+profiles.active.controlLabel(name)).position(x:CGFloat(c.x),y:CGFloat(c.y))
        } else {
            art(name).frame(width:size,height:size)
                .scaleEffect(held.contains(name) ? 0.90 : 1)
                .accessibilityLabel(profiles.active.controlLabel(name))
                .accessibilityAddTraits(.isButton)
                .accessibilityAction {if access.enabled {last=name+" pressed"}}
                .position(x:CGFloat(c.x),y:CGFloat(c.y))
        }
    }
    private func stickArtwork(size: CGFloat) -> some View {
        ZStack {
            art("STICK_RING").frame(width:size,height:size)
            art("STICK_KNOB").frame(width:size*0.58,height:size*0.58)
                .offset(x:editing ? 0:CGFloat(stickValue.x)*size*0.30,
                        y:editing ? 0:CGFloat(stickValue.y)*size*0.30)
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
                Text(access.dataMessage).font(.caption2)
                    .foregroundStyle(access.dataMessage.hasPrefix("PASS") ? .mint : .orange)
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
                        CameraPreview(look:cameraLook,walking:walking).allowsHitTesting(false)
                        Color.black.opacity(0.18).allowsHitTesting(false)
                        VStack(spacing:3) {
                            Image(systemName:"plus").font(.system(size:20,weight:.regular))
                            Text(String(format:"กล้อง %.0f° / %.0f°",cameraLook.yaw,cameraLook.pitch)).font(.caption2)
                            if access.enabled && !editing && profiles.active.input.look.area != .off {
                                Text("ปัดพื้นที่ว่างเพื่อหันกล้อง").font(.caption2)
                            }
                        }.padding(5).background(.black.opacity(0.25),in:RoundedRectangle(cornerRadius:6))
                            .position(x:w*0.5,y:h*0.52).allowsHitTesting(false)
                        Group {
                            ForEach(displayedSlots.filter{$0 != "STICK"},id:\.self) {name in
                                button(name,width:w,height:h)
                            }
                            if displayedSlots.contains("STICK") {joystick(width:w,height:h)}
                        }
                        .allowsHitTesting(access.enabled || editing)
                        .opacity(editing ? max(0.55,profiles.active.opacity) : profiles.active.opacity*(access.enabled ? 1 : 0.35))
                        if access.enabled && !editing && !hideTouch && !editor {
                            ControlTouchLayer(regions:displayedSlots.map {name in
                                let size=diameter(name,width:w,height:h)
                                let c=center(name,width:w,height:h,size:size)
                                return TouchRegion(name:name,center:CGPoint(x:CGFloat(c.x),y:CGFloat(c.y)),radius:size/2,square:PCKeyboardOptions.slots.contains(name) || (profiles.active.styles.resolved(name).form?.generousSquareHit ?? false))
                            },options:profiles.active.input) {state in
                                guard access.enabled && !editing else{return}
                                held=state.held;stickValue=state.stick
                                if state.cameraDX != 0 || state.cameraDY != 0 {
                                    cameraLook.move(dx:state.cameraDX,dy:state.cameraDY,span:Double(min(w,h)),options:profiles.active.input.look)
                                }
                                let buttons=state.held.sorted().map{profiles.active.controlLabel($0)}.joined(separator:" + ")
                                let vector=String(format:"%.2f, %.2f",state.stick.x,state.stick.y)
                                let actions=profiles.active.input.pc.mode != .gamepad ?
                                    profiles.active.input.logicalActions(state.held).sorted().joined(separator:" + "):""
                                let mapping=actions.isEmpty ? "":" → "+actions
                                last=state.cameraActive ? (buttons.isEmpty ? "หมุนกล้อง" : buttons+" + กล้อง"+mapping) :
                                    (buttons.isEmpty ? "Released" : buttons+mapping+" · "+vector)
                            }.id(profiles.active.input.pc.mode).accessibilityHidden(true)
                        }
                        if hideTouch && !editing {
                            Label("เชื่อมต่อจอยแล้ว · ซ่อนปุ่มสัมผัส",systemImage:"gamecontroller.fill")
                                .font(.headline).allowsHitTesting(false)
                        }
                    }.coordinateSpace(name:"control-canvas")
                }
                HStack(spacing:8) {
                    Text(profiles.active.name+" · "+profiles.active.input.pc.mode.title+" · "+profiles.active.theme.title).font(.caption).lineLimit(1)
                    if !editing {
                        Button {cameraLook=CameraLookState();walking=CameraWalkPosition()} label:{Label("คืนมุมกล้อง",systemImage:"arrow.counterclockwise")}
                            .font(.caption2).buttonStyle(.bordered).disabled(!access.enabled)
                    }
                    Spacer()
                    Text(editing ? "บันทึกตำแหน่งอัตโนมัติ" : (access.enabled ? last : "Controls locked"))
                        .font(.callout.weight(.semibold)).lineLimit(1)
                }.padding(.horizontal,12)
                HStack(spacing:10) {
                    Text(timeLeft).foregroundStyle(expirySoon ? .orange : .mint)
                    if showDiagnostics {
                        Spacer(minLength:5)
                        Text(String(format:"จอ %.0f FPS · %.1f ms · RAM แอป %.0f MB · ร้อน %d/3",
                                    diagnostics.screenFPS,diagnostics.interval,diagnostics.appMiB,diagnostics.thermal))
                        Text("แนะนำ "+String(target.height)+"p / "+String(target.fps)+" fps")
                    }
                }.font(.caption2).lineLimit(1).minimumScaleFactor(0.65).padding(.horizontal,12)
            }.padding(.vertical,8)
        }
        .foregroundStyle(.white)
        .preferredColorScheme(.dark)
        .sheet(isPresented:$editor) {
            ControlThemeEditor(store:profiles,beginPlacement:{clearTouch();livePositions.removeAll();editing=true})
                .preferredColorScheme(.dark)
        }
        .onAppear {diagnostics.startLink();controllerAttached = !GCController.controllers().isEmpty}
        .onDisappear {diagnostics.stopLink();clearTouch()}
        .onReceive(walkTimer) { _ in
            if access.enabled && !editor && !editing && !hideTouch && scenePhase == .active &&
                (stickValue.x != 0 || stickValue.y != 0) {
                walking.step(stickValue,yaw:cameraLook.yaw,seconds:1.0/30)
            }
        }
        .onReceive(timer) { _ in now=Int64(Date().timeIntervalSince1970);access.checkWhileActive() }
        .onReceive(NotificationCenter.default.publisher(for:.GCControllerDidConnect)) { _ in
            controllerAttached = !GCController.controllers().isEmpty;clearTouch()
        }
        .onReceive(NotificationCenter.default.publisher(for:.GCControllerDidDisconnect)) { _ in
            controllerAttached = !GCController.controllers().isEmpty;clearTouch()
        }
        .onChange(of:diagnostics.connected) {old,new in
            if old==false && new==true {access.checkWhileActive()} // Local demo fixture only
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active {access.checkWhileActive();diagnostics.startLink()}
            else {diagnostics.stopLink();clearTouch()}
        }
        .onChange(of: access.enabled) { _, enabled in if !enabled {clearTouch()} }
        .onChange(of: editor) { _, showing in if showing {clearTouch()} }
        .onChange(of: profiles.active.id) {_,_ in clearTouch()}
        .onChange(of: profiles.active.input.pc.mode) {_,_ in clearTouch()}
    }
}

@main struct ControlOfflineDemo: App {
    var body: some Scene { WindowGroup { DemoView() } }
}
