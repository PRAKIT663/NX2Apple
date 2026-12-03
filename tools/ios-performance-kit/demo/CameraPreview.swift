import SwiftUI
import UIKit
import SceneKit

/// Original neutral 3D orientation test, not any existing game or game asset.
struct CameraPreview:UIViewRepresentable {
    let look:CameraLookState
    let walking:CameraWalkPosition
    func makeCoordinator()->Coordinator {Coordinator()}
    func makeUIView(context:Context)->SCNView {
        let v=SCNView()
        v.scene=context.coordinator.scene
        v.pointOfView=context.coordinator.camera
        v.backgroundColor=UIColor(red:0.10,green:0.18,blue:0.23,alpha:1)
        v.antialiasingMode = .multisampling2X
        v.allowsCameraControl=false
        v.isUserInteractionEnabled=false
        v.rendersContinuously=false
        return v
    }
    func updateUIView(_ v:SCNView,context:Context) {
        context.coordinator.camera.position=SCNVector3(Float(walking.x),2.3,Float(walking.z))
        context.coordinator.camera.eulerAngles=SCNVector3(Float(look.pitch*Double.pi/180),Float(-look.yaw*Double.pi/180),0)
        v.setNeedsDisplay()
    }
    final class Coordinator {
        let scene=SCNScene()
        let camera=SCNNode()
        init() {
            scene.background.contents=UIColor(red:0.12,green:0.21,blue:0.29,alpha:1)
            camera.camera=SCNCamera()
            camera.camera?.fieldOfView=74
            camera.camera?.zFar=55
            camera.position=SCNVector3(0,2.3,0)
            scene.rootNode.addChildNode(camera)
            func box(_ w:CGFloat,_ h:CGFloat,_ l:CGFloat,_ x:Float,_ y:Float,_ z:Float,_ color:UIColor) {
                let node=SCNNode(geometry:SCNBox(width:w,height:h,length:l,chamferRadius:0.03))
                node.geometry?.firstMaterial?.diffuse.contents=color
                node.geometry?.firstMaterial?.lightingModel = .constant
                node.position=SCNVector3(x,y,z);scene.rootNode.addChildNode(node)
            }
            box(42,0.10,42,0,-0.05,0,UIColor(red:0.22,green:0.30,blue:0.33,alpha:1))
            for i in -10...10 {
                let q=Float(i)*2
                box(0.025,0.02,40,q,0.025,0,UIColor(white:0.44,alpha:1))
                box(40,0.02,0.025,0,0.025,q,UIColor(white:0.44,alpha:1))
            }
            let colors:[UIColor]=[.systemTeal,.systemOrange,.systemPurple,.systemBlue,.systemMint,.systemPink]
            for i in 0..<12 {
                let a=Double(i)*Double.pi/6
                let r:Float=10
                let x=Float(sin(a))*r,z = -Float(cos(a))*r
                let h=CGFloat(2+i%3)
                box(1.2,h,1.2,x,Float(h/2),z,colors[i%colors.count])
                box(1.7,0.25,1.7,x,Float(h)+0.18,z,UIColor(white:0.83,alpha:1))
            }
            box(1.7,0.65,1.7,0,0.33,-4,UIColor(white:0.65,alpha:1))
        }
    }
}
