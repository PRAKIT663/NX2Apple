import Foundation

/// Full virtual-controller state, not title-specific keyboard injection.
/// A host owns its logical action bindings and its actual camera renderer.
public struct RuntimeControlFrame:Equatable,Sendable {
    public let pressed:[String]
    public let movementX:Double
    public let movementY:Double
    public let cameraDX:Double
    public let cameraDY:Double
    public let cameraActive:Bool
    public static let neutral=RuntimeControlFrame(pressed:[],movementX:0,movementY:0,cameraDX:0,cameraDY:0,cameraActive:false)
    static func make(held:Set<String>,movement:ControlPoint,dx:Double,dy:Double,span:Double,
                     active:Bool,options:ControlInputOptions)->Self {
        let look=options.look
        let length=hypot(movement.x,movement.y)
        let magnitude=length.isFinite ? max(1,length):1
        let x=movement.x.isFinite ? movement.x/magnitude:0,y=movement.y.isFinite ? movement.y/magnitude:0
        let camera=active && look.area != .off && span.isFinite && span>0 && dx.isFinite && dy.isFinite
        let cx=camera ? ControlProfile.limit(dx/span,-1,1,fallback:0)*look.sensitivity*(look.invertX ? -1:1):0
        let cy=camera ? ControlProfile.limit(dy/span,-1,1,fallback:0)*look.sensitivity*(look.invertY ? 1:-1):0
        return .init(pressed:options.logicalActions(held).sorted(),movementX:x,movementY:y,cameraDX:cx,cameraDY:cy,cameraActive:camera)
    }
}
