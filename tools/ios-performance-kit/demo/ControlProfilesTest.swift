import Foundation

@main struct ControlProfilesTest {
    static func require(_ condition: @autoclosure () -> Bool, _ name: String) {
        guard condition() else { fatalError("FAIL: " + name) }
    }
    static func main() throws {
        var lib=ControlProfileLibrary.initial()
        let original=lib.active.id
        var changed=lib.active
        changed.theme = .dark
        changed.scale=2
        changed.opacity=0
        changed.positions["A"] = .init(x:-1,y:2)
        changed.positions["unknown"] = .init(x:0,y:0)
        changed.individualScale["A"] = 2
        changed.individualScale["STICK"] = .nan
        lib.update(changed)
        require(lib.active.scale==1.30 && lib.active.opacity==0.25,"range clamp")
        require(lib.active.point("A")==ControlPoint(x:0,y:1),"coordinate clamp")
        require(lib.active.positions["unknown"]==nil,"unknown slot discarded")
        require(lib.active.individualScale["A"]==1.25 && lib.active.individualScale["STICK"]==1,"individual size sanitation")
        let c=lib.active.point("A").center(width:800,height:250,diameter:80)
        require(c==ControlPoint(x:40,y:210),"visible on canvas")
        require(ControlPoint(x:0,y:1).center(width:20,height:30,diameter:80)==ControlPoint(x:10,y:15),"small canvas")
        let copy=lib.active.copy(named:" Custom ")
        require(lib.add(copy) && copy.id != original && lib.active.name=="Custom","copy profile")
        require(lib.active.theme == .dark && lib.active.point("A")==ControlPoint(x:0,y:1),"copy settings")
        lib.update(lib.active.reset())
        require(lib.active.theme == .ember && lib.active.scale==1 && lib.active.positions.isEmpty,"reset only selected")
        lib.select(original)
        require(lib.active.theme == .dark,"other profile retained")
        let data=try JSONEncoder().encode(lib)
        let restored=ControlProfileLibrary.decode(data)
        require(restored==lib,"persistent round trip")
        require(ControlProfileLibrary.decode(Data("bad".utf8)).profiles.count==1,"invalid data fallback")
        var dup=lib;dup.profiles.append(dup.profiles[0]);dup.selected=UUID()
        require(dup.sanitized().profiles.count==2 && dup.sanitized().selected==original,"dedupe and selection recovery")
        require(lib.remove(copy.id) && !lib.remove(original),"keep at least one profile")
        for n in 1..<ControlProfile.maxProfiles { require(lib.add(lib.active.copy(named:"P\(n)")),"add profile") }
        require(!lib.add(lib.active.copy(named:"overflow")),"profile limit")
        let oldProfile=ControlProfileLibrary.decode(try JSONEncoder().encode(ControlProfileLibrary.initial()))
        require(oldProfile.active.input.sensitivity==1 && oldProfile.active.input.deadZone==0.12,"default controls")
        var input=ControlInputOptions()
        input.sensitivity=9;input.deadZone=9;input.hidden=["A","invalid"]
        require(input.sanitized().sensitivity==2 && input.sanitized().deadZone==0.35 && input.sanitized().hidden==["A"],"input bounds")
        require(input.joystick(x:0.1,y:0)==ControlPoint(x:0,y:0),"dead zone")
        require(input.joystick(x:1,y:0)==ControlPoint(x:1,y:0),"full stick")
        let t=PerformanceMode.automatic
        require(t.targets(ramGiB:4,thermal:0,lowPower:false) == .init(height:540,fps:30),"automatic small memory")
        require(t.targets(ramGiB:8,thermal:0,lowPower:false) == .init(height:720,fps:60),"automatic larger memory")
        require(PerformanceMode.quality.targets(ramGiB:8,thermal:3,lowPower:false) == .init(height:480,fps:30),"thermal safety")
        require(PerformanceMode.performance.targets(ramGiB:8,thermal:0,lowPower:true) == .init(height:540,fps:30),"low power")
        let package=ProfilePackage(profile:lib.active,pngs:["A":Data([1,2,3])])
        let decoded=try ProfilePackage.decode(package.encoded())
        require(decoded.profile==package.profile && decoded.pngs==package.pngs,"profile package round trip")
        let bad=ProfilePackage(profile:lib.active,pngs:["../outside":Data([1])])
        require((try? ProfilePackage.decode(bad.encoded()))==nil,"reject unknown/path slot")
        var unsupported=package;unsupported.version=2
        require((try? ProfilePackage.decode(unsupported.encoded()))==nil,"wrong package version")
        var look=CameraLookState()
        var camera=CameraLookOptions()
        require(camera.area.accepts(x:0.8,y:0.5) && !camera.area.accepts(x:0.2,y:0.5),"camera gesture zone")
        look.move(dx:100,dy:-50,span:200,options:camera)
        require(look.yaw==60 && look.pitch==25,"relative camera movement")
        camera.invertX=true;camera.invertY=true
        look.move(dx:100,dy:-50,span:200,options:camera)
        require(look==CameraLookState(),"inverse axes and no jump")
        look.move(dx:0,dy:1000,span:200,options:camera)
        require(look.pitch==75,"pitch clamp")
        camera.area = .off
        let before=look
        look.move(dx:200,dy:200,span:200,options:camera)
        require(look==before,"disabled camera")
        var pc=PCKeyboardOptions()
        pc.enabled=true
        pc.targets=["PC_SPACE":"R","PC_W":"A","PC_LMB":"invalid"]
        require(pc.sanitized().targets==["PC_SPACE":"R"],"PC mapping allowlist")
        require(pc.sanitized().mappedActions(["PC_SPACE","PC_LMB","PC_W"])==["R","A"],"PC mapped actions and defaults")
        require(pc.movementVector(["PC_W","PC_S"])==ControlPoint(x:0,y:0),"opposite PC keys cancel")
        let diagonal=pc.movementVector(["PC_W","PC_D"])
        require(abs(hypot(diagonal.x,diagonal.y)-1)<0.000001 && diagonal.x>0 && diagonal.y<0,"PC diagonal normalized")
        var pcProfile=ControlProfile()
        var pcInput=pcProfile.input;pcInput.keyboard=pc;pcProfile.options=pcInput
        require(pcProfile.activeLayoutSlots==PCKeyboardOptions.slots && !pcProfile.activeLayoutSlots.contains("STICK"),"PC layout")
        let pcRoundtrip=try JSONDecoder().decode(ControlProfile.self,from:JSONEncoder().encode(pcProfile))
        require(pcRoundtrip.input.pc.enabled && pcRoundtrip.input.pc.target("PC_SPACE")=="R","PC profile persistence")
        var walk=CameraWalkPosition()
        walk.step(pc.movementVector(["PC_W"]),yaw:0,seconds:0.1)
        require(walk.z<0 && abs(walk.x)<0.000001,"PC movement in original scene")
        walk=CameraWalkPosition()
        walk.step(pc.movementVector(["PC_W"]),yaw:90,seconds:0.1)
        require(walk.x>0 && abs(walk.z)<0.000001,"movement camera relative")
        var hybrid=ControlProfile()
        hybrid.positions["A"] = .init(x:0.7,y:0.6)
        hybrid.individualScale["A"]=0.8
        var hybridInput=hybrid.input
        var hybridPC=hybridInput.pc;hybridPC.setMode(.hybrid);hybridInput.keyboard=hybridPC
        hybrid.options=hybridInput
        require(hybrid.activeLayoutSlots.contains("STICK") && hybrid.activeLayoutSlots.contains("PC_W"),"Hybrid slots")
        require(hybrid.input.activeHidden.contains("PC_W") && !hybrid.input.activeHidden.contains("PC_SPACE"),"default hybrid controls")
        hybridInput.setVisible("PC_W",true);hybridInput.setVisible("A",false);hybrid.options=hybridInput
        require(!hybrid.input.activeHidden.contains("PC_W") && hybrid.input.activeHidden.contains("A"),"individual hybrid visibility")
        hybrid.setPoint("A",.init(x:0.4,y:0.5));hybrid.setIndividual("A",1.2)
        require(hybrid.point("A")==ControlPoint(x:0.4,y:0.5) && hybrid.individual("A")==1.2,"hybrid geometry")
        require(hybrid.input.movement(held:["PC_W"],analog:.init(x:0.0,y:1.0))==ControlPoint(x:0,y:0),"hybrid movement opposition")
        let both=hybrid.input.movement(held:["PC_W"],analog:.init(x:1,y:0))
        require(abs(hypot(both.x,both.y)-1)<0.000001,"hybrid combined vector clamp")
        require(hybrid.input.logicalActions(["A","PC_LMB"])==["A"] && hybrid.input.logicalActions(["PC_LMB"])==["A"],"hybrid duplicate action ownership")
        var restoredHybrid=try JSONDecoder().decode(ControlProfile.self,from:JSONEncoder().encode(hybrid))
        require(restoredHybrid.input.pc.mode == .hybrid && restoredHybrid.point("A")==ControlPoint(x:0.4,y:0.5),"hybrid profile persistence")
        var gpInput=restoredHybrid.input;var gpPC=gpInput.pc;gpPC.setMode(.gamepad);gpInput.keyboard=gpPC;restoredHybrid.options=gpInput
        require(restoredHybrid.point("A")==ControlPoint(x:0.7,y:0.6) && restoredHybrid.individual("A")==0.8 && !restoredHybrid.input.activeHidden.contains("A"),"gamepad layout retained")
        require(ControlTheme.allCases.count==10 && ControlTheme.allCases.compactMap(\.bundleDirectory).count==8,"10 themes, 8 art packs")
        var themed=ControlProfile();themed.theme = .jade
        require(try! JSONDecoder().decode(ControlProfile.self,from:JSONEncoder().encode(themed)).theme == .jade,"theme profile persistence")
        var libraryStyles=ButtonStyleLibrary()
        libraryStyles.defaults.form = .octagon
        libraryStyles.defaults.tint = .blue
        libraryStyles.slots["A"]=ButtonAppearance(form:.capsule,content:.both,label:" Accelerator and more ",glyph:.vehicle,opacity:0.1)
        libraryStyles.slots["unknown"]=ButtonAppearance(form:.diamond)
        let safeStyles=libraryStyles.sanitized()
        require(ButtonForm.allCases.count==8 && ControlGlyph.allCases.count>=18,"style variety")
        require(safeStyles.resolved("B").form == .octagon && safeStyles.resolved("B").tint == .blue,"style inheritance")
        require(safeStyles.resolved("A").form == .capsule && safeStyles.resolved("A").label=="Accelerat" && safeStyles.resolved("A").opacity==0.25,"per-slot style sanitation")
        require(safeStyles.slots["unknown"]==nil,"reject unknown style slot")
        var styled=ControlProfile();styled.buttonStyles=safeStyles
        let restoredStyle=try JSONDecoder().decode(ControlProfile.self,from:JSONEncoder().encode(styled))
        require(restoredStyle.styles==safeStyles && restoredStyle.controlLabel("A")=="Accelerat","style profile round trip")
        let runtimeFrame=RuntimeControlFrame.make(held:["A","PC_LMB"],movement:.init(x:1,y:1),
            dx:50,dy:-50,span:100,active:true,options:hybrid.input)
        require(runtimeFrame.pressed==["A"] && abs(hypot(runtimeFrame.movementX,runtimeFrame.movementY)-1)<0.000001,"runtime control callback mapping")
        require(runtimeFrame.cameraDX==0.5 && runtimeFrame.cameraDY==0.5 && runtimeFrame.cameraActive,"signed relative camera axes")
        require(RuntimeControlFrame.neutral.pressed.isEmpty && RuntimeControlFrame.neutral.movementX==0 &&
            RuntimeControlFrame.neutral.cameraDX==0,"neutral release frame")
        print("PASS: reusable control profile bounds, per-button position/size, selection, copy/reset, persistence and profile limits")
    }
}
