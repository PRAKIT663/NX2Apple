import Foundation

enum PerformanceMode: String, CaseIterable, Codable, Identifiable {
    case performance, balanced, quality, battery, automatic
    var id:String {rawValue}
    var title:String {
        switch self {
        case .performance:return "ลื่นไหล"
        case .balanced:return "สมดุล"
        case .quality:return "ภาพสวย"
        case .battery:return "ประหยัดแบตเตอรี่"
        case .automatic:return "อัตโนมัติ"
        }
    }
    struct Targets: Equatable { let height:Int;let fps:Int }
    // Recommendations only. An actual renderer must apply its own supported settings.
    func targets(ramGiB:Double,thermal:Int,lowPower:Bool) -> Targets {
        if thermal>=3{return .init(height:480,fps:30)}
        if thermal>=2 || lowPower || self == .battery{return .init(height:540,fps:30)}
        switch self {
        case .performance:return .init(height:540,fps:60)
        case .balanced:return .init(height:720,fps:60)
        case .quality:return .init(height:1080,fps:30)
        case .battery:return .init(height:540,fps:30)
        case .automatic:return .init(height:ramGiB<=5 ? 540:720,fps:ramGiB<=5 ? 30:60)
        }
    }
}
