import SwiftUI
import UIKit
import SceneKit
import EmberRuntimeControls

/// Separate original host. This executable links the built Framework instead
/// of compiling its private input, theme or profile source into the app.
@MainActor final class RuntimeHostStatus:ObservableObject {
    @Published private(set) var frameLabel="Framework ready · controls locked"
    @Published private(set) var frames=0
    func receive(_ frame:RuntimeControlFrame) {
        frames += 1
        let buttons=frame.pressed.isEmpty ? "—":frame.pressed.joined(separator:" + ")
        frameLabel=String(format:"%@ · เดิน %.2f, %.2f%@",buttons,frame.movementX,frame.movementY,
                          frame.cameraActive ? " · กล้อง":"")
    }
}

@MainActor final class RuntimeFrameworkCanvasController:UIViewController {
    let status:RuntimeHostStatus
    private var controls:RuntimeControlHost?
    private let sceneView=SCNView()
    private let camera=SCNNode()
    private var yaw=0.0,pitch=0.0,x=0.0,z=0.0
    private var input=RuntimeControlFrame.neutral
    private var link:CADisplayLink?
    private var previousTime:CFTimeInterval=0
    private var authorized=false
    private var suspended=true
    private var settingsRequest=0
    init(status:RuntimeHostStatus){self.status=status;super.init(nibName:nil,bundle:nil)}
    required init?(coder:NSCoder){fatalError("Use init(status:)")}
    override func viewDidLoad(){
        super.viewDidLoad()
        view.backgroundColor = .black
        let scene=SCNScene()
        scene.background.contents=UIColor(red:0.13,green:0.22,blue:0.29,alpha:1)
        camera.camera=SCNCamera();camera.camera?.fieldOfView=75;camera.camera?.zFar=60
        camera.position=SCNVector3(0,2.2,0);scene.rootNode.addChildNode(camera)
        func block(_ w:CGFloat,_ h:CGFloat,_ l:CGFloat,_ px:Float,_ py:Float,_ pz:Float,_ c:UIColor){
            let node=SCNNode(geometry:SCNBox(width:w,height:h,length:l,chamferRadius:0.02))
            node.geometry?.firstMaterial?.diffuse.contents=c
            node.geometry?.firstMaterial?.lightingModel = .constant
            node.position=SCNVector3(px,py,pz);scene.rootNode.addChildNode(node)
        }
        block(44,0.1,44,0,-0.05,0,UIColor(red:0.19,green:0.27,blue:0.32,alpha:1))
        for i in -10...10 {
            let p=Float(i)*2
            block(0.025,0.02,40,p,0.025,0,UIColor(white:0.43,alpha:1))
            block(40,0.02,0.025,0,0.025,p,UIColor(white:0.43,alpha:1))
        }
        let colors:[UIColor]=[.systemTeal,.systemOrange,.systemPurple,.systemBlue,.systemMint,.systemPink]
        for i in 0..<12 {
            let angle=Double(i)*Double.pi/6,px=Float(sin(angle))*10,pz = -Float(cos(angle))*10
            let h=CGFloat(2+i%3)
            block(1.3,h,1.3,px,Float(h/2),pz,colors[i%colors.count])
            block(1.7,0.22,1.7,px,Float(h)+0.13,pz,.lightGray)
        }
        sceneView.scene=scene;sceneView.pointOfView=camera
        sceneView.allowsCameraControl=false;sceneView.rendersContinuously=false
        sceneView.antialiasingMode = .multisampling2X
        view.addSubview(sceneView);sceneView.translatesAutoresizingMaskIntoConstraints=false
        NSLayoutConstraint.activate([
            sceneView.leadingAnchor.constraint(equalTo:view.leadingAnchor),sceneView.trailingAnchor.constraint(equalTo:view.trailingAnchor),
            sceneView.topAnchor.constraint(equalTo:view.topAnchor),sceneView.bottomAnchor.constraint(equalTo:view.bottomAnchor)])
        let host=RuntimeControlHost(onInput:{[weak self] frame in self?.accept(frame)})
        controls=host
        host.mount(in:self,container:view)
        host.setAuthorized(false)
        host.setSuspended(true)
    }
    override func viewDidAppear(_ animated:Bool){
        super.viewDidAppear(animated)
        if !suspended {controls?.setSuspended(false)}
        if link==nil {
            let display=CADisplayLink(target:self,selector:#selector(step(_:)))
            display.add(to:.main,forMode:.common);link=display
        }
    }
    override func viewDidDisappear(_ animated:Bool){
        super.viewDidDisappear(animated)
        link?.invalidate();link=nil;previousTime=0
        controls?.setSuspended(true);input = .neutral
    }
    func apply(authorized value:Bool,foreground:Bool,request:Int){
        loadViewIfNeeded()
        if value != authorized {authorized=value;controls?.setAuthorized(value)}
        let nextSuspended = !foreground
        if nextSuspended != suspended {
            suspended=nextSuspended;controls?.setSuspended(nextSuspended)
        }
        if request != settingsRequest {settingsRequest=request;controls?.openSettings()}
    }
    func shutdown(){link?.invalidate();link=nil;controls?.unmount();controls=nil;input = .neutral}
    private func accept(_ frame:RuntimeControlFrame) {
        // Independent host guard; an overlay callback is never authorization.
        let f=(authorized && !suspended) ? frame:.neutral
        input=f
        if f.cameraActive {
            yaw=(yaw+f.cameraDX*120).truncatingRemainder(dividingBy:360)
            pitch=min(75,max(-75,pitch+f.cameraDY*100))
            updateCamera()
        }
        DispatchQueue.main.async {[weak status = self.status] in status?.receive(f)}
    }
    @objc private func step(_ display:CADisplayLink){
        defer {previousTime=display.timestamp}
        guard previousTime>0,authorized,!suspended else{return}
        let dt=min(0.1,max(0,display.timestamp-previousTime))
        guard input.movementX != 0 || input.movementY != 0 else{return}
        let a=yaw*Double.pi/180,r=input.movementX,f = -input.movementY
        x=min(7.5,max(-7.5,x+(r*cos(a)+f*sin(a))*3*dt))
        z=min(7.5,max(-7.5,z+(r*sin(a)-f*cos(a))*3*dt))
        updateCamera()
    }
    private func updateCamera(){
        camera.position=SCNVector3(Float(x),2.2,Float(z))
        camera.eulerAngles=SCNVector3(Float(pitch*Double.pi/180),Float(-yaw*Double.pi/180),0)
        sceneView.setNeedsDisplay()
    }
}

struct RuntimeFrameworkCanvas:UIViewControllerRepresentable {
    let status:RuntimeHostStatus
    let authorized:Bool,foreground:Bool
    let settingsRequest:Int
    func makeUIViewController(context:Context)->RuntimeFrameworkCanvasController {
        RuntimeFrameworkCanvasController(status:status)
    }
    func updateUIViewController(_ c:RuntimeFrameworkCanvasController,context:Context){
        c.apply(authorized:authorized,foreground:foreground,request:settingsRequest)
    }
    static func dismantleUIViewController(_ c:RuntimeFrameworkCanvasController,coordinator:()){
        c.shutdown()
    }
}

struct RuntimeFrameworkTestView:View {
    @StateObject private var auth=DemoAccess()
    @StateObject private var status=RuntimeHostStatus()
    @StateObject private var diagnostics=RuntimeDiagnostics()
    @State private var request=0
    @State private var verifiedForeground=false
    @Environment(\.scenePhase) private var phase
    @AppStorage("original-performance-mode") private var mode=PerformanceMode.automatic.rawValue
    @AppStorage("original-show-diagnostics") private var showDiagnostics=true
    private let timer=Timer.publish(every:3,on:.main,in:.common).autoconnect()
    private var target:PerformanceMode.Targets {
        (PerformanceMode(rawValue:mode) ?? .automatic).targets(ramGiB:diagnostics.ramGiB,
            thermal:diagnostics.thermal,lowPower:diagnostics.lowPower)
    }
    var body:some View {
        VStack(spacing:5) {
            Text("EMBER · FRAMEWORK HOST TEST").font(.headline)
            Text(auth.message).font(.caption).foregroundStyle(auth.enabled ? .mint:.orange)
            HStack(spacing:6) {
                Button("Activate fixture"){auth.activate()}
                Button("Check offline"){auth.offline()}
                Button("Test expiry"){auth.expiryTest()}
                Button("Revoke test"){auth.revoke()}
                Button{request &+= 1}label:{Label("ปรับปุ่ม",systemImage:"slider.horizontal.3")}
            }.font(.caption).buttonStyle(.bordered).lineLimit(1).minimumScaleFactor(0.7)
            RuntimeFrameworkCanvas(status:status,authorized:auth.enabled,foreground:verifiedForeground,
                                  settingsRequest:request)
                .overlay(alignment:.center) {
                    Image(systemName:"plus").font(.title3).foregroundStyle(.white.opacity(0.8)).allowsHitTesting(false)
                }
            HStack {
                Text(auth.enabled ? status.frameLabel:"Controls locked").font(.caption).lineLimit(1)
                Spacer()
                Text("Frames \(status.frames)").font(.caption2)
            }.padding(.horizontal,8)
            if showDiagnostics {
                Text(String(format:"จอ %.0f FPS · %.1f ms · RAM แอป %.0f MB · ร้อน %d/3 · แนะนำ %dp / %d fps",
                    diagnostics.screenFPS,diagnostics.interval,diagnostics.appMiB,diagnostics.thermal,target.height,target.fps))
                    .font(.caption2).lineLimit(1).minimumScaleFactor(0.65)
            }
            Text("Original test scene · embedded Framework · no game Data")
                .font(.caption2).foregroundStyle(.secondary)
        }
        .padding(.vertical,6).foregroundStyle(.white).background(.black)
        .preferredColorScheme(.dark)
        .onAppear {
            auth.checkWhileActive();verifiedForeground=phase == .active;diagnostics.startLink()
        }
        .onDisappear {verifiedForeground=false;diagnostics.stopLink()}
        .onChange(of:phase){_,value in
            if value == .active {auth.checkWhileActive();verifiedForeground=true;diagnostics.startLink()}
            else {verifiedForeground=false;diagnostics.stopLink()}
        }
        .onReceive(timer){_ in auth.checkWhileActive()}
    }
}
@main struct RuntimeFrameworkHostDemo:App {
    var body:some Scene {WindowGroup {RuntimeFrameworkTestView()}}
}
