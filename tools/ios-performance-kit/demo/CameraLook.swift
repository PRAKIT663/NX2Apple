import Foundation

enum CameraSwipeArea: String, CaseIterable, Codable, Identifiable {
    case off,right,half,free
    var id:String {rawValue}
    var title:String {
        switch self {
        case .off:return "ปิด"
        case .right:return "ด้านขวา 1/3"
        case .half:return "ครึ่งจอด้านขวา"
        case .free:return "พื้นที่ว่างทั้งหมด"
        }
    }
    func accepts(x:Double,y:Double)->Bool {
        guard x.isFinite,y.isFinite,(0...1).contains(x),(0...1).contains(y) else{return false}
        switch self {
        case .off:return false
        case .right:return x>=2.0/3.0
        case .half:return x>=0.5
        case .free:return true
        }
    }
}
struct CameraLookOptions: Codable,Equatable {
    var area:CameraSwipeArea = .half
    var sensitivity:Double=1
    var invertX=false
    var invertY=false
    func sanitized()->Self {
        var p=self
        p.sensitivity=ControlProfile.limit(sensitivity,0.5,2,fallback:1)
        return p
    }
}
struct CameraLookState:Codable,Equatable {
    var yaw:Double=0
    var pitch:Double=0
    // Relative drag, not an absolute touch-down position. No rotation on touch
    // release, and camera never snaps back to a center after lifting a finger.
    mutating func move(dx:Double,dy:Double,span:Double,options:CameraLookOptions) {
        let o=options.sanitized()
        guard o.area != .off,dx.isFinite,dy.isFinite,span.isFinite,span>0 else{return}
        let x=ControlProfile.limit(dx/span,-1,1,fallback:0)*120*o.sensitivity*(o.invertX ? -1:1)
        let y=ControlProfile.limit(dy/span,-1,1,fallback:0)*100*o.sensitivity*(o.invertY ? 1:-1)
        yaw=(yaw+x).truncatingRemainder(dividingBy:360)
        if yaw>180 {yaw-=360}
        if yaw < -180 {yaw+=360}
        pitch=ControlProfile.limit(pitch+y,-75,75,fallback:0)
    }
}

struct CameraWalkPosition:Equatable {
    var x:Double=0
    var z:Double=0
    mutating func step(_ vector:ControlPoint,yaw:Double,seconds:Double) {
        guard vector.x.isFinite,vector.y.isFinite,yaw.isFinite,seconds.isFinite,seconds>0 else{return}
        let dt=min(seconds,0.10),speed=3.0
        let angle=yaw*Double.pi/180
        let mag=max(1,hypot(vector.x,vector.y)),right=vector.x/mag,forward = -vector.y/mag
        x=ControlProfile.limit(x+(right*cos(angle)+forward*sin(angle))*speed*dt,-7.5,7.5,fallback:0)
        z=ControlProfile.limit(z+(right*sin(angle)-forward*cos(angle))*speed*dt,-7.5,7.5,fallback:0)
    }
}
