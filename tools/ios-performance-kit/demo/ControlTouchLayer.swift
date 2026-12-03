import UIKit
import SwiftUI

struct TouchRegion {
    let name:String
    let center:CGPoint
    let radius:CGFloat
    var square=false
    func contains(_ p:CGPoint)->Bool {
        square ? (abs(p.x-center.x)<=radius && abs(p.y-center.y)<=radius) :
            hypot(p.x-center.x,p.y-center.y)<=radius
    }
}
struct TouchState {
    var held:Set<String>=[]
    var stick=ControlPoint(x:0,y:0)
    var cameraDX:Double=0
    var cameraDY:Double=0
    var cameraActive=false
}
struct ControlTouchLayer:UIViewRepresentable {
    let regions:[TouchRegion]
    let options:ControlInputOptions
    let changed:(TouchState)->Void
    func makeUIView(context:Context)->TouchView {
        let v=TouchView();v.isMultipleTouchEnabled=true;v.backgroundColor = .clear;return v
    }
    func updateUIView(_ view:TouchView,context:Context) {
        view.regions=regions;view.options=options;view.changed=changed
    }
    final class TouchView:UIView {
        var regions:[TouchRegion]=[]
        var options=ControlInputOptions()
        var changed:((TouchState)->Void)?
        private var touches:[ObjectIdentifier:String]=[:]
        private var stickTouch:ObjectIdentifier?
        private var movementTouches:Set<ObjectIdentifier>=[]
        private var cameraTouch:ObjectIdentifier?
        private var cameraLast=CGPoint.zero
        private var lookDX:Double=0,lookDY:Double=0
        private var stick=ControlPoint(x:0,y:0)
        private let feedback=UIImpactFeedbackGenerator(style:.light)
        private func region(_ p:CGPoint)->TouchRegion? {regions.reversed().first(where:{$0.contains(p)})}
        private func cameraAt(_ p:CGPoint)->Bool {
            guard bounds.width>0,bounds.height>0 else{return false}
            return options.look.area.accepts(x:Double(p.x/bounds.width),y:Double(p.y/bounds.height))
        }
        override func point(inside point:CGPoint,with event:UIEvent?)->Bool {region(point) != nil || cameraAt(point)}
        private func emit(){
            let held=Set(touches.values)
            let vector=options.pc.enabled ? options.pc.movementVector(held):stick
            changed?(.init(held:held,stick:vector,cameraDX:lookDX,cameraDY:lookDY,cameraActive:cameraTouch != nil))
            lookDX=0;lookDY=0
        }
        private func moveStick(_ touch:UITouch) {
            guard let r=regions.first(where:{$0.name=="STICK"}),r.radius>0 else{return}
            let p=touch.location(in:self),range=max(1,r.radius*0.60)
            stick=options.joystick(x:Double((p.x-r.center.x)/range),y:Double((p.y-r.center.y)/range))
        }
        override func touchesBegan(_ set:Set<UITouch>,with event:UIEvent?) {
            for t in set {
                let id=ObjectIdentifier(t)
                let p=t.location(in:self)
                guard let r=region(p) else {
                    if cameraTouch==nil && cameraAt(p) {cameraTouch=id;cameraLast=p}
                    continue
                }
                if r.name=="STICK" {
                    guard stickTouch==nil else{continue}
                    stickTouch=id;moveStick(t)
                }
                touches[id]=r.name
                if PCKeyboardOptions.movement.contains(r.name) {movementTouches.insert(id)}
                if options.vibration {feedback.impactOccurred()}
            }
            emit()
        }
        override func touchesMoved(_ set:Set<UITouch>,with event:UIEvent?) {
            for t in set {
                let id=ObjectIdentifier(t)
                if movementTouches.contains(id) {
                    if let r=region(t.location(in:self)),PCKeyboardOptions.movement.contains(r.name) {touches[id]=r.name}
                    else {touches.removeValue(forKey:id)}
                }
                else if id==stickTouch {moveStick(t)}
                else if id==cameraTouch {
                    let p=t.location(in:self)
                    lookDX+=Double(p.x-cameraLast.x);lookDY+=Double(p.y-cameraLast.y);cameraLast=p
                }
            }
            emit()
        }
        private func finish(_ set:Set<UITouch>) {
            for t in set {
                let id=ObjectIdentifier(t);touches.removeValue(forKey:id);movementTouches.remove(id)
                if stickTouch==id {stickTouch=nil;stick = .init(x:0,y:0)}
                if cameraTouch==id {cameraTouch=nil}
            }
            emit()
        }
        override func touchesEnded(_ set:Set<UITouch>,with event:UIEvent?) {finish(set)}
        override func touchesCancelled(_ set:Set<UITouch>,with event:UIEvent?) {finish(set)}
    }
}
