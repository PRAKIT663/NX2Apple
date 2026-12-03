import UIKit
import EmberRuntimeControls

// Compile the public API from a separate consumer module.
// Actual authorized state and actual renderer remain owned by the host.
@MainActor final class ConsumerCheck:UIViewController {
    private var controls:RuntimeControlHost?
    private(set) var frame=RuntimeControlFrame.neutral
    func prepareOverlay(){
        let overlay=RuntimeControlHost(onInput:{[weak self] value in self?.frame=value})
        overlay.mount(in:self,container:view)
        overlay.setAuthorized(false)
        controls=overlay
    }
    func hostAuthorizationChanged(_ authorized:Bool){controls?.setAuthorized(authorized)}
    func editControls(){controls?.openSettings()}
    func pause(){controls?.setSuspended(true)}
    func stop(){controls?.unmount();controls=nil}
}
