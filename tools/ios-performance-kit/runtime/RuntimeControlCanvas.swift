import SwiftUI
import UIKit
import GameController

/// Same original art, saved profiles and multi-touch layer as the test app,
/// without the synthetic scene or test activation UI.
struct RuntimeControlCanvas:View {
    @ObservedObject var model:RuntimeHostModel
    @ObservedObject var profiles:ControlProfileStore
    @State private var held:Set<String>=[]
    @State private var stick=ControlPoint(x:0,y:0)
    @State private var drag:[String:ControlPoint]=[:]
    @State private var controllerAttached=false
    private var hidden:Bool {controllerAttached && profiles.active.input.hideWithController}
    private var slots:[String] {
        profiles.active.activeLayoutSlots.filter{!profiles.active.input.activeHidden.contains($0)}
    }
    private var editing:Bool {model.editing}
    private func clear(){held=[];stick = .init(x:0,y:0)}
    @ViewBuilder private func art(_ name:String)->some View {
        if name=="STICK_RING" || name=="STICK_KNOB" {
            ControlArtwork(name:name,theme:profiles.active.theme,imported:profiles.images[name])
        } else {StyledButtonArtwork(slot:name,profile:profiles.active,imported:profiles.images[name])}
    }
    private func size(_ name:String,_ w:CGFloat,_ h:CGFloat)->CGFloat {
        let base:CGFloat
        if PCKeyboardOptions.slots.contains(name) {
            base=min(76,h*0.20,w*(PCKeyboardOptions.movement.contains(name) ? 0.074:0.105))
        } else if name=="STICK" {base=min(156,h*0.36,w*0.24)}
        else if ["L","R","ZL","ZR"].contains(name) {base=min(58,h*0.15,w*0.091)}
        else {base=min(80,h*0.19,w*0.12)}
        return min(max(40,base*CGFloat(profiles.active.multiplier(name))),w,h)
    }
    private func center(_ name:String,_ w:CGFloat,_ h:CGFloat,_ d:CGFloat)->ControlPoint {
        (drag[name] ?? profiles.active.point(name)).center(width:Double(w),height:Double(h),diameter:Double(d))
    }
    private func move(_ name:String,_ w:CGFloat,_ h:CGFloat,_ d:CGFloat)->some Gesture {
        DragGesture(minimumDistance:0,coordinateSpace:.named("ember-runtime-canvas"))
            .onChanged{v in
                guard editing,w>0,h>0 else{return}
                let origin=profiles.active.point(name).center(width:Double(w),height:Double(h),diameter:Double(d))
                drag[name]=ControlPoint(x:(origin.x+Double(v.translation.width))/Double(w),y:(origin.y+Double(v.translation.height))/Double(h)).sanitized()
            }.onEnded{_ in
                if editing,let p=drag[name],w>0,h>0 {
                    let c=p.center(width:Double(w),height:Double(h),diameter:Double(d))
                    profiles.update{$0.setPoint(name,.init(x:c.x/Double(w),y:c.y/Double(h)))}
                }
                drag.removeValue(forKey:name)
            }
    }
    @ViewBuilder private func item(_ name:String,_ w:CGFloat,_ h:CGFloat)->some View {
        let d=size(name,w,h),p=center(name,w,h,d)
        let picture=Group {
            if name=="STICK" {
                ZStack {
                    art("STICK_RING").frame(width:d,height:d)
                    art("STICK_KNOB").frame(width:d*0.58,height:d*0.58)
                        .offset(x:CGFloat(stick.x)*d*0.30,y:CGFloat(stick.y)*d*0.30)
                }
            } else {art(name).frame(width:d,height:d).scaleEffect(held.contains(name) && !editing ? 0.9:1)}
        }.frame(width:d,height:d)
        if editing {
            picture.overlay(RoundedRectangle(cornerRadius:8).strokeBorder(Color.white.opacity(0.6),style:StrokeStyle(lineWidth:1,dash:[4,3])))
                .contentShape(Rectangle()).gesture(move(name,w,h,d))
                .position(x:CGFloat(p.x),y:CGFloat(p.y))
        } else {
            picture.allowsHitTesting(false).position(x:CGFloat(p.x),y:CGFloat(p.y))
        }
    }
    var body:some View {
        GeometryReader {g in
            let w=g.size.width,h=g.size.height
            ZStack {
                if (model.authorized && !model.suspended && !hidden) || editing {
                    ForEach(slots,id:\.self){name in item(name,w,h)}
                        .opacity(editing ? max(0.55,profiles.active.opacity):profiles.active.opacity)
                }
                if model.inputAllowed && !hidden {
                    ControlTouchLayer(regions:slots.map{name in
                        let d=size(name,w,h),p=center(name,w,h,d)
                        return TouchRegion(name:name,center:CGPoint(x:CGFloat(p.x),y:CGFloat(p.y)),radius:d/2,
                            square:PCKeyboardOptions.slots.contains(name) || (profiles.active.styles.resolved(name).form?.generousSquareHit ?? false))
                    },options:profiles.active.input){state in
                        guard model.inputAllowed else{return}
                        held=state.held;stick=state.stick
                        model.publish(state,span:Double(min(w,h)),options:profiles.active.input)
                    }.id(model.epoch)
                }
                if editing {
                    VStack {
                        HStack {
                            Text("ลากจัดวางปุ่ม").font(.caption).foregroundStyle(.white)
                            Button("เสร็จสิ้น"){model.editing=false;drag.removeAll();model.reset()}.buttonStyle(.borderedProminent)
                        }.padding(6).background(.black.opacity(0.6),in:RoundedRectangle(cornerRadius:10))
                        Spacer()
                    }
                }
            }.coordinateSpace(name:"ember-runtime-canvas")
        }
        .sheet(isPresented:$model.editor){
            ControlThemeEditor(store:profiles,beginPlacement:{model.reset();model.editing=true})
                .preferredColorScheme(.dark)
        }
        .onAppear{controllerAttached = !GCController.controllers().isEmpty}
        .onDisappear{clear();model.reset()}
        .onChange(of:model.epoch){_,_ in clear()}
        .onChange(of:model.editor){_,_ in model.reset()}
        .onChange(of:profiles.active.id){_,_ in model.reset()}
        .onChange(of:profiles.active.input.pc.mode){_,_ in model.reset()}
        .onReceive(NotificationCenter.default.publisher(for:.GCControllerDidConnect)){_ in
            controllerAttached = !GCController.controllers().isEmpty;model.reset()
        }
        .onReceive(NotificationCenter.default.publisher(for:.GCControllerDidDisconnect)){_ in
            controllerAttached = !GCController.controllers().isEmpty;model.reset()
        }
        .onReceive(NotificationCenter.default.publisher(for:UIApplication.willResignActiveNotification)){_ in
            model.suspended=true;model.reset()
        }
    }
}
