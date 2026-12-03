import Foundation
import UIKit

/// Immutable snapshot for Objective-C UIKit consumers. Movement and camera
/// coordinates have the same meaning as RuntimeControlFrame, and pressedActions
/// is the complete current set of logical actions (not a series of presses).
@objc(EmberRuntimeInputFrame) public final class RuntimeObjCFrame:NSObject {
    @objc public let pressedActions:[String]
    @objc public let movementX:Double
    @objc public let movementY:Double
    @objc public let cameraDX:Double
    @objc public let cameraDY:Double
    @objc public let cameraActive:Bool

    init(_ frame:RuntimeControlFrame) {
        pressedActions=frame.pressed
        movementX=frame.movementX;movementY=frame.movementY
        cameraDX=frame.cameraDX;cameraDY=frame.cameraDY;cameraActive=frame.cameraActive
        super.init()
    }
}

/// Objective-C entry point for an existing, independently authorized UIKit host.
/// All calls and input callbacks are main-thread only. No authorization is issued
/// here; the caller must verify entitlement before enabling input.
@MainActor @objc(EmberRuntimeControlBridge) public final class RuntimeObjCBridge:NSObject {
    private let host:RuntimeControlHost

    @objc(initWithInputHandler:) public init(inputHandler:@escaping (RuntimeObjCFrame)->Void) {
        host=RuntimeControlHost {frame in inputHandler(RuntimeObjCFrame(frame))}
        super.init()
    }

    /// Remounting never inherits an authorized playing session.
    @objc(mountInViewController:container:) public func mount(in parent:UIViewController,container:UIView) {
        host.setAuthorized(false)
        host.setSuspended(true)
        host.mount(in:parent,container:container)
    }

    @objc public func setAuthorized(_ authorized:Bool) {host.setAuthorized(authorized)}
    @objc public func setSuspended(_ suspended:Bool) {host.setSuspended(suspended)}
    @objc public func openSettings() {host.openSettings()}
    @objc public func unmount() {
        host.setAuthorized(false)
        host.setSuspended(true)
        host.unmount()
    }
}
