import SwiftUI
import UIKit
import EmberRuntimeControls

/// Keeps the existing NX2Apple library, sheets, services and settings intact.
/// Controller and graphics defaults are an additional app-owned settings sheet.
struct RuntimeShellContainer<Library:View>:View {
    let library:Library
    init(library:Library) {self.library=library}
    @StateObject private var access=ShellOfflineAccess()
    @State private var showSettings=false
    @Environment(\.scenePhase) private var phase
    private let clock=Timer.publish(every:5,on:.main,in:.common).autoconnect()
    var body:some View {
        Group {
            if access.canUseLibrary {
                library.safeAreaInset(edge:.bottom,spacing:0) {
                    HStack {
                        Image(systemName:"gamecontroller").foregroundStyle(.orange)
                        Text("คอนโทรลและกราฟิก").font(.subheadline.weight(.semibold))
                        Spacer()
                        Button {showSettings=true} label:{Image(systemName:"gearshape.fill").frame(width:44,height:44)}
                            .accessibilityLabel("ตั้งค่าคอนโทรลและกราฟิก")
                    }.padding(.horizontal,14).background(.ultraThinMaterial)
                }
            } else {
                VStack(spacing:16) {
                    Image(systemName:"lock.shield").font(.largeTitle)
                    Text("NX2Apple").font(.title.bold())
                    Text(access.label).multilineTextAlignment(.center)
                    Button(access.busy ? "กำลังตรวจสอบ…":"ตรวจสอบสิทธิ์อีกครั้ง") {Task{await access.refresh()}}
                        .buttonStyle(.borderedProminent).disabled(access.busy)
                    Button("สถานะการเชื่อมต่อ") {showSettings=true}
                }.frame(maxWidth:.infinity,maxHeight:.infinity).padding()
            }
        }
        .sheet(isPresented:$showSettings){RuntimeShellSettings(access:access)}
        .onAppear{access.begin()}
        .onChange(of:phase){_,new in if new == .active {Task{await access.refresh()}}}
        .onReceive(clock){_ in access.tick()}
    }
}

private struct RuntimeShellSettings:View {
    @ObservedObject var access:ShellOfflineAccess
    @Environment(\.dismiss) private var dismiss
    @AppStorage("original-performance-mode") private var performance=PerformanceMode.automatic.rawValue
    @AppStorage("shell-preview-resolution") private var resolution=0
    @AppStorage("shell-preview-fps") private var fps=0
    @AppStorage("original-show-diagnostics") private var showDiagnostics=false
    @State private var preview=false
    var body:some View {
        NavigationStack {
            Form {
                Section("คอนโทรล") {
                    Button {preview=true} label:{Label("ปรับปุ่มและโปรไฟล์",systemImage:"gamecontroller.fill")}.disabled(!access.canUseLibrary)
                    Text("ธีม รูปทรง ตำแหน่ง ความโปร่งใส นำเข้า PNG และโปรไฟล์ จอย / PC / Hybrid ใช้ระบบเดิม")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section("กราฟิกฉากปรับคอนโทรล") {
                    Picker("โปรไฟล์ประสิทธิภาพ",selection:$performance) {
                        ForEach(PerformanceMode.allCases){Text($0.title).tag($0.rawValue)}
                    }
                    Picker("ความละเอียดส่งภาพ",selection:$resolution) {
                        Text("อัตโนมัติ").tag(0);Text("Native").tag(-1)
                        ForEach([540,720,860,1080],id:\.self){Text("\($0)p").tag($0)}
                    }
                    Picker("เป้าหมาย FPS",selection:$fps) {
                        Text("อัตโนมัติ").tag(0);Text("30 FPS").tag(30);Text("60 FPS").tag(60)
                    }
                    Toggle("แสดง FPS จอ · RAM · อุณหภูมิ",isOn:$showDiagnostics)
                    Text("ใช้กับฉากปรับคอนโทรลของโปรแกรมนี้ ไม่ใช่ความละเอียดหรือ FPS ของแอปที่ฝังใน Shell · ยังมีการจำกัดตามความร้อน")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section("สิทธิ์และออฟไลน์") {
                    Text(access.label)
                    if let expiry=access.expiresAt {LabeledContent("หมดอายุ",value:Date(timeIntervalSince1970:Double(expiry)).formatted())}
                    if access.state != .unconfigured {Button("ตรวจสอบสิทธิ์"){Task{await access.refresh()}}.disabled(access.busy)}
                    Text("รองรับใบอนุญาตที่ลงนาม 24 ชั่วโมงเมื่อกำหนดผู้ให้สิทธิ์แล้ว · ไม่มีระบบเข้ารหัส Data")
                        .font(.footnote).foregroundStyle(.secondary)
                }
                Section("เกี่ยวกับ") { Text("NX2Apple · โปรแกรมส่วนกลาง ไม่มีไฟล์เกมใน IPA") }
            }.navigationTitle("ตั้งค่า NX2Apple").navigationBarTitleDisplayMode(.inline)
                .toolbar {ToolbarItem(placement:.confirmationAction){Button("เสร็จสิ้น"){dismiss()}}}
        }.fullScreenCover(isPresented:$preview){RuntimeShellControlsPreview(access:access)}
    }
}

private struct RuntimeShellControlsPreview:View {
    @ObservedObject var access:ShellOfflineAccess
    @StateObject private var status=RuntimeHostStatus()
    @StateObject private var diagnostics=RuntimeDiagnostics()
    @State private var request=0
    @Environment(\.dismiss) private var dismiss
    @Environment(\.scenePhase) private var phase
    @AppStorage("original-performance-mode") private var performance=PerformanceMode.automatic.rawValue
    @AppStorage("shell-preview-resolution") private var resolution=0
    @AppStorage("shell-preview-fps") private var fps=0
    @AppStorage("original-show-diagnostics") private var showDiagnostics=false
    private var target:PerformanceMode.Targets {
        let recommended=(PerformanceMode(rawValue:performance) ?? .automatic).targets(ramGiB:diagnostics.ramGiB,thermal:diagnostics.thermal,lowPower:diagnostics.lowPower)
        let constrained=diagnostics.thermal>=2 || diagnostics.lowPower
        let height=resolution == 0 ? recommended.height : resolution
        return .init(height:constrained ? (height < 0 ? recommended.height : min(height,recommended.height)):height,
                     fps:constrained ? min(fps == 0 ? recommended.fps:fps,recommended.fps):(fps == 0 ? recommended.fps:fps))
    }
    var body:some View {
        ZStack {
            RuntimeFrameworkCanvas(status:status,authorized:access.canUseLibrary,foreground:phase == .active,
                settingsRequest:request,renderHeight:target.height,renderFPS:target.fps).ignoresSafeArea()
            Image(systemName:"plus").foregroundStyle(.white.opacity(0.7)).allowsHitTesting(false)
        }
        .overlay(alignment:.top) {
            HStack(spacing:8) {
                Button {dismiss()} label:{Image(systemName:"chevron.backward").frame(width:44,height:44)}.accessibilityLabel("กลับ")
                Button {request &+= 1} label:{Image(systemName:"gearshape").frame(width:44,height:44)}.accessibilityLabel("ปรับปุ่ม")
            }.background(.black.opacity(0.60),in:Capsule()).foregroundStyle(.white)
        }
        .overlay(alignment:.bottom) {
            if showDiagnostics {
                VStack {
                    Text(String(format:"จอ %.0f FPS · RAM %.0f MB · ร้อน %d/3",diagnostics.screenFPS,diagnostics.appMiB,diagnostics.thermal))
                    Text("ฉาก \(status.viewport) · เป้าหมาย \(target.height < 0 ? "Native" : "\(target.height)p") / \(target.fps) FPS")
                }.font(.caption2).padding(6).foregroundStyle(.white).background(.black.opacity(0.6),in:RoundedRectangle(cornerRadius:8)).allowsHitTesting(false)
            }
        }.preferredColorScheme(.dark)
        .onAppear{diagnostics.startLink()}.onDisappear{diagnostics.stopLink()}
        .onChange(of:phase){_,new in if new == .active{diagnostics.startLink()}else{diagnostics.stopLink()}}
    }
}
