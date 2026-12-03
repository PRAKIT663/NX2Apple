import SwiftUI
import UIKit
import GameController

/// An embeddable control-only runtime for apps that own their renderer and input.
/// The host controls authorization. Does not issue codes, open game files,
/// provide a fixture key, or modify an existing license/data policy.
@MainActor public final class RuntimeControlHost:NSObject {
    private let model:RuntimeHostModel
    private var controller:RuntimeOverlayController?
    public init(onInput:@escaping (RuntimeControlFrame)->Void) {
        model=RuntimeHostModel(onInput:onInput)
        super.init()
    }
    public func mount(in parent:UIViewController,container:UIView) {
        unmount()
        let child=RuntimeOverlayController(model:model)
        parent.addChild(child)
        container.addSubview(child.view)
        child.view.translatesAutoresizingMaskIntoConstraints=false
        NSLayoutConstraint.activate([
            child.view.leadingAnchor.constraint(equalTo:container.leadingAnchor),
            child.view.trailingAnchor.constraint(equalTo:container.trailingAnchor),
            child.view.topAnchor.constraint(equalTo:container.topAnchor),
            child.view.bottomAnchor.constraint(equalTo:container.bottomAnchor)])
        child.didMove(toParent:parent)
        controller=child
        model.mounted=true;model.reset()
    }
    /// The owning app sets this only after its own authorized session checks.
    public func setAuthorized(_ value:Bool){model.authorized=value;model.reset()}
    public func openSettings(){guard model.mounted else{return};model.reset();model.editor=true}
    public func setSuspended(_ value:Bool){model.suspended=value;model.reset()}
    public func unmount(){
        model.mounted=false;model.editor=false;model.editing=false;model.reset()
        if let c=controller {
            c.willMove(toParent:nil);c.view.removeFromSuperview();c.removeFromParent()
        }
        controller=nil
    }
}

@MainActor final class RuntimeHostModel:ObservableObject {
    let store=ControlProfileStore()
    let onInput:(RuntimeControlFrame)->Void
    @Published var authorized=false
    @Published var mounted=false
    @Published var suspended=false
    @Published var editor=false
    @Published var editing=false
    @Published var epoch=0
    init(onInput:@escaping (RuntimeControlFrame)->Void){self.onInput=onInput}
    var inputAllowed:Bool {authorized && mounted && !suspended && !editor && !editing}
    func reset(){epoch &+= 1;onInput(.neutral)}
    func publish(_ state:TouchState,span:Double,options:ControlInputOptions){
        guard inputAllowed else{return}
        onInput(RuntimeControlFrame.make(held:state.held,movement:state.stick,dx:state.cameraDX,dy:state.cameraDY,
                                        span:span,active:state.cameraActive,options:options))
    }
}

/// Outside explicitly claimed touch regions, UIKit falls through to the
/// underlying host view. No invisible full-screen hit catcher is installed.
@MainActor private final class RuntimePassthroughView:UIView {
    weak var model:RuntimeHostModel?
    override func hitTest(_ point:CGPoint,with event:UIEvent?)->UIView? {
        guard !isHidden,alpha>0.01,isUserInteractionEnabled,let model,model.mounted else{return nil}
        if model.editing || model.editor {return super.hitTest(point,with:event)}
        guard model.inputAllowed else{return nil}
        func find(_ parent:UIView)->ControlTouchLayer.TouchView? {
            if parent.isHidden || parent.alpha<=0.01 {return nil}
            if let view=parent as? ControlTouchLayer.TouchView{return view}
            for child in parent.subviews.reversed(){if let v=find(child){return v}}
            return nil
        }
        guard let touch=find(self) else{return nil}
        let local=touch.convert(point,from:self)
        return touch.point(inside:local,with:event) ? touch.hitTest(local,with:event):nil
    }
}

@MainActor private final class RuntimeOverlayController:UIViewController {
    let model:RuntimeHostModel
    init(model:RuntimeHostModel){self.model=model;super.init(nibName:nil,bundle:nil)}
    required init?(coder:NSCoder){fatalError("Use init(model:)")}
    override func loadView(){
        let pass=RuntimePassthroughView();pass.model=model;pass.backgroundColor = .clear;view=pass
    }
    override func viewDidLoad(){
        super.viewDidLoad()
        let hosting=UIHostingController(rootView:RuntimeControlCanvas(model:model,profiles:model.store))
        addChild(hosting);view.addSubview(hosting.view);hosting.view.backgroundColor = .clear
        hosting.view.translatesAutoresizingMaskIntoConstraints=false
        NSLayoutConstraint.activate([
            hosting.view.leadingAnchor.constraint(equalTo:view.leadingAnchor),hosting.view.trailingAnchor.constraint(equalTo:view.trailingAnchor),
            hosting.view.topAnchor.constraint(equalTo:view.topAnchor),hosting.view.bottomAnchor.constraint(equalTo:view.bottomAnchor)])
        hosting.didMove(toParent:self)
    }
}
