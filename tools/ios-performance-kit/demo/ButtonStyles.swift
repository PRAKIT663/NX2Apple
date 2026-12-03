import Foundation

enum ButtonForm:String,Codable,CaseIterable,Identifiable {
    case theme, circle, roundedSquare, octagon, diamond, capsule, outline, textOnly
    var id:String {rawValue}
    var title:String {
        switch self {
        case .theme:return "รูปตามธีม"
        case .circle:return "วงกลม"
        case .roundedSquare:return "สี่เหลี่ยมมุมมน"
        case .octagon:return "แปดเหลี่ยม"
        case .diamond:return "ข้าวหลามตัด"
        case .capsule:return "แคปซูล"
        case .outline:return "วงแหวนโปร่งใส"
        case .textOnly:return "ตัวอักษรล้วน"
        }
    }
    var generousSquareHit:Bool {
        switch self {case .roundedSquare,.diamond,.capsule,.textOnly:return true;default:return false}
    }
}
enum ButtonContent:String,Codable,CaseIterable,Identifiable {
    case automatic, letters, icon, both
    var id:String {rawValue}
    var title:String {
        switch self {case .automatic:return "ตามธีม";case .letters:return "ชื่อปุ่ม";case .icon:return "ไอคอน";case .both:return "ชื่อ + ไอคอน"}
    }
}
enum ButtonTint:String,Codable,CaseIterable,Identifiable {
    case theme, white, warm, blue, green, red, gold, purple
    var id:String {rawValue}
    var title:String {
        switch self {
        case .theme:return "สีตามธีม";case .white:return "ขาวหม่น";case .warm:return "ส้ม"
        case .blue:return "ฟ้า";case .green:return "เขียว";case .red:return "แดง"
        case .gold:return "ทอง";case .purple:return "ม่วง"
        }
    }
    var rgb:UInt32? {
        switch self {
        case .theme:return nil;case .white:return 0xc7cbd0;case .warm:return 0xc1723d;case .blue:return 0x77a8d6
        case .green:return 0x81a98a;case .red:return 0xbb746d;case .gold:return 0xc1a368;case .purple:return 0xa997c5
        }
    }
}
enum ControlGlyph:String,Codable,CaseIterable,Identifiable {
    case automatic, none, attack, defense, energy, dash, jump, target, camera, vehicle, steer, flag, interact,
         character, star, reload, menu, check, back, up, down
    var id:String {rawValue}
    var title:String {
        switch self {
        case .automatic:return "อัตโนมัติ";case .none:return "ไม่มีไอคอน";case .attack:return "มือ / โจมตี"
        case .defense:return "โล่ / ป้องกัน";case .energy:return "สายฟ้า / พลัง";case .dash:return "วิ่ง"
        case .jump:return "กระโดด";case .target:return "เป้าหมาย";case .camera:return "กล้อง"
        case .vehicle:return "รถ";case .steer:return "พวงมาลัย";case .flag:return "ธง"
        case .interact:return "แตะ / ใช้งาน";case .character:return "ตัวละคร";case .star:return "ดาว"
        case .reload:return "หมุน / โหลดใหม่";case .menu:return "เมนู";case .check:return "ยืนยัน"
        case .back:return "ย้อนกลับ";case .up:return "ขึ้น";case .down:return "ลง"
        }
    }
    var systemName:String? {
        switch self {
        case .automatic,.none:return nil
        case .attack:return "hand.raised.fill";case .defense:return "shield.fill";case .energy:return "bolt.fill"
        case .dash:return "figure.run";case .jump:return "arrow.up";case .target:return "scope"
        case .camera:return "camera.fill";case .vehicle:return "car.fill";case .steer:return "steeringwheel"
        case .flag:return "flag.fill";case .interact:return "hand.tap.fill";case .character:return "person.fill"
        case .star:return "star.fill";case .reload:return "arrow.clockwise";case .menu:return "line.3.horizontal"
        case .check:return "checkmark";case .back:return "arrow.uturn.backward";case .up:return "chevron.up";case .down:return "chevron.down"
        }
    }
    static func suggested(_ slot:String)->Self {
        switch slot {
        case "A","PC_LMB":return .attack
        case "Y","PC_RMB":return .defense
        case "X":return .energy
        case "B","PC_SPACE":return .jump
        case "PC_SHIFT":return .dash
        case "PC_W":return .up
        case "PC_S":return .down
        default:return .none
        }
    }
}

/// Optional fields mean the slot inherits profile-wide defaults.
struct ButtonAppearance:Codable,Equatable {
    var form:ButtonForm?
    var content:ButtonContent?
    var tint:ButtonTint?
    var label:String?
    var glyph:ControlGlyph?
    var opacity:Double?
    func sanitized()->Self {
        var p=self
        if let raw=label {
            let clean=String(raw.trimmingCharacters(in:.whitespacesAndNewlines).prefix(9))
            p.label=clean.isEmpty ? nil:clean
        }
        p.opacity=opacity.map{ControlProfile.limit($0,0.25,1,fallback:1)}
        return p
    }
}
struct ButtonStyleLibrary:Codable,Equatable {
    var defaults=ButtonAppearance()
    var slots:[String:ButtonAppearance]=[:]
    func sanitized()->Self {
        var p=self
        p.defaults=defaults.sanitized()
        // Only form, display and tint are appropriate defaults for all buttons.
        p.defaults.label=nil;p.defaults.glyph=nil;p.defaults.opacity=nil
        p.slots=slots.filter{ControlProfile.layoutSlots.contains($0.key) && $0.key != "STICK"}
            .mapValues{$0.sanitized()}
        return p
    }
    func resolved(_ slot:String)->ButtonAppearance {
        let value=slots[slot] ?? ButtonAppearance()
        return ButtonAppearance(form:value.form ?? defaults.form ?? .theme,
            content:value.content ?? defaults.content ?? .automatic,
            tint:value.tint ?? defaults.tint ?? .theme,label:value.label,
            glyph:value.glyph,opacity:value.opacity ?? 1)
    }
}
