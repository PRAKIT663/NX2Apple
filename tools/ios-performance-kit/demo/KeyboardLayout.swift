import Foundation

enum ControlLayoutMode:String,Codable,CaseIterable,Identifiable {
    case gamepad,pc,hybrid
    var id:String {rawValue}
    var title:String {
        switch self {
        case .gamepad:return "จอยปกติ"
        case .pc:return "PC · WASD"
        case .hybrid:return "Hybrid · จอย + PC"
        }
    }
}

/// A keyboard-shaped touch layout for a controller-based host. Labels do not
/// imply the host natively receives a Windows keyboard or mouse event.
struct PCKeyboardOptions: Codable,Equatable {
    static let movement=["PC_W","PC_A","PC_S","PC_D"]
    static let actions=["PC_Q","PC_E","PC_TAB","PC_CTRL","PC_LMB","PC_RMB","PC_SPACE","PC_SHIFT"]
    static let slots=movement+actions
    static let controllerTargets=["A","B","X","Y","L","R","ZL","ZR"]
    static let defaultLabels=["PC_W":"W","PC_A":"A","PC_S":"S","PC_D":"D",
        "PC_Q":"Q","PC_E":"E","PC_TAB":"Tab","PC_CTRL":"Ctrl","PC_LMB":"LMB","PC_RMB":"RMB",
        "PC_SPACE":"Space","PC_SHIFT":"Shift"]
    static let defaultTargets=["PC_Q":"L","PC_E":"R","PC_TAB":"ZL","PC_CTRL":"ZR",
        "PC_LMB":"A","PC_RMB":"Y","PC_SPACE":"B","PC_SHIFT":"X"]
    static let defaultPositions:[String:ControlPoint]=[
        "PC_W":.init(x:0.14,y:0.50),"PC_A":.init(x:0.066,y:0.80),
        "PC_S":.init(x:0.14,y:0.80),"PC_D":.init(x:0.214,y:0.80),
        "PC_Q":.init(x:0.10,y:0.16),"PC_E":.init(x:0.20,y:0.16),
        "PC_TAB":.init(x:0.78,y:0.16),"PC_CTRL":.init(x:0.91,y:0.16),
        "PC_LMB":.init(x:0.78,y:0.47),"PC_RMB":.init(x:0.91,y:0.47),
        "PC_SPACE":.init(x:0.78,y:0.81),"PC_SHIFT":.init(x:0.91,y:0.81)]
    static let hybridDefaultHidden:Set<String>=["PC_W","PC_A","PC_S","PC_D","PC_TAB","PC_CTRL","PC_LMB","PC_RMB"]
    static let hybridPositions:[String:ControlPoint]=[
        "PC_Q":.init(x:0.27,y:0.17),"PC_E":.init(x:0.38,y:0.17),
        "PC_TAB":.init(x:0.53,y:0.17),"PC_CTRL":.init(x:0.64,y:0.17),
        "PC_W":.init(x:0.37,y:0.46),"PC_A":.init(x:0.29,y:0.70),
        "PC_S":.init(x:0.37,y:0.70),"PC_D":.init(x:0.45,y:0.70),
        "PC_SPACE":.init(x:0.54,y:0.86),"PC_SHIFT":.init(x:0.54,y:0.57),
        "PC_LMB":.init(x:0.66,y:0.34),"PC_RMB":.init(x:0.66,y:0.88)
    ]
    var enabled=false
    var hybrid:Bool? // migration from existing saved v1.4 layouts
    var mode:ControlLayoutMode {hybrid==true ? .hybrid : (enabled ? .pc:.gamepad)}
    mutating func setMode(_ value:ControlLayoutMode) {
        enabled=value != .gamepad; hybrid=value == .hybrid
    }
    var labels:[String:String]=[:]
    var targets:[String:String]=[:]
    func sanitized()->Self{
        var p=self
        if p.hybrid==true {p.enabled=true}
        p.labels=labels.filter{Self.actions.contains($0.key)}.mapValues{
            String($0.trimmingCharacters(in:.whitespacesAndNewlines).prefix(9))
        }.filter{!$0.value.isEmpty}
        p.targets=targets.filter{Self.actions.contains($0.key) && Self.controllerTargets.contains($0.value)}
        return p
    }
    func label(_ slot:String)->String {labels[slot] ?? Self.defaultLabels[slot] ?? slot}
    func target(_ slot:String)->String? {targets[slot] ?? Self.defaultTargets[slot]}
    func mappedActions(_ held:Set<String>)->Set<String>{
        Set(held.compactMap{Self.actions.contains($0) ? target($0) : nil})
    }
    /// Opposing keys cancel. Diagonal movement is normalized to full stick.
    func movementVector(_ held:Set<String>)->ControlPoint{
        let x=Double((held.contains("PC_D") ? 1:0)-(held.contains("PC_A") ? 1:0))
        let y=Double((held.contains("PC_S") ? 1:0)-(held.contains("PC_W") ? 1:0))
        let d=max(1,hypot(x,y))
        return .init(x:x/d,y:y/d)
    }
}
