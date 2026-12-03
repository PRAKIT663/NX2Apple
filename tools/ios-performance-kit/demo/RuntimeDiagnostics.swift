import SwiftUI
import UIKit
import Darwin
import Network

@MainActor final class RuntimeDiagnostics:NSObject,ObservableObject {
    @Published private(set) var screenFPS=0.0
    @Published private(set) var interval=0.0
    @Published private(set) var appMiB=0.0
    @Published private(set) var thermal=0
    @Published private(set) var lowPower=false
    @Published private(set) var connected:Bool?=nil
    let ramGiB=Double(ProcessInfo.processInfo.physicalMemory)/1073741824
    private var link:CADisplayLink?
    private var count=0
    private var start:CFTimeInterval=0
    private let network=NWPathMonitor()
    private let networkQueue=DispatchQueue(label:"original-control-network-status")
    override init(){
        super.init()
        network.pathUpdateHandler={[weak self] path in
            let available=path.status == .satisfied
            DispatchQueue.main.async {self?.connected=available}
        }
        network.start(queue:networkQueue)
    }
    func startLink(){
        guard link==nil else{return}
        let display=CADisplayLink(target:self,selector:#selector(tick(_:)))
        display.add(to:.main,forMode:.common);link=display;start=0;count=0
    }
    func stopLink(){link?.invalidate();link=nil;start=0;count=0}
    @objc private func tick(_ link:CADisplayLink){
        if start==0 {start=link.timestamp;return}
        count+=1
        let elapsed=link.timestamp-start
        guard elapsed>=1 else{return}
        screenFPS=Double(count)/elapsed
        interval=1000*elapsed/Double(max(1,count))
        thermal=ProcessInfo.processInfo.thermalState.rawValue
        lowPower=ProcessInfo.processInfo.isLowPowerModeEnabled
        var info=mach_task_basic_info()
        var n=mach_msg_type_number_t(MemoryLayout<mach_task_basic_info>.size/MemoryLayout<natural_t>.size)
        let r=withUnsafeMutablePointer(to:&info){p in
            p.withMemoryRebound(to:integer_t.self,capacity:Int(n)){q in
                task_info(mach_task_self_,task_flavor_t(MACH_TASK_BASIC_INFO),q,&n)
            }
        }
        if r==KERN_SUCCESS {appMiB=Double(info.resident_size)/1048576}
        count=0;start=link.timestamp
    }
    deinit {network.cancel()}
}
