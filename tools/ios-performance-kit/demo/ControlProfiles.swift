import Foundation

enum ControlTheme: String, Codable, CaseIterable, Identifiable {
    case ember, bronze, minimal, dark, arctic, crimson, jade, amethyst, steel, sandstone
    var id: String { rawValue }
    var title: String {
        switch self {
        case .ember: return "Ember Energy · ส้ม–ฟ้า"
        case .bronze: return "Obsidian Matte · ทองแดง"
        case .minimal: return "Minimal · เรียบโปร่งใส"
        case .dark: return "Carbon · สีดำ"
        case .arctic: return "Arctic Frost · น้ำแข็งฟ้า"
        case .crimson: return "Crimson · แดงเข้ม"
        case .jade: return "Jade · เขียวหยก"
        case .amethyst: return "Amethyst · ม่วงอัญมณี"
        case .steel: return "Steel · เหล็กเทา"
        case .sandstone: return "Sandstone · ทรายทอง"
        }
    }
    var bundleDirectory:String? {
        switch self {
        case .ember:return "Controls"
        case .bronze:return "ControlsBronze"
        case .minimal,.dark:return nil
        default:return "ControlThemes/"+rawValue
        }
    }
    var accents:(warm:UInt32,cool:UInt32) {
        switch self {
        case .ember:return (0xc1723d,0x5990bc)
        case .bronze:return (0xb99c70,0x8fa5a5)
        case .minimal,.dark:return (0xc7cbd0,0xc7cbd0)
        case .arctic:return (0x8bb7ce,0x6c91c9)
        case .crimson:return (0xbc6f61,0xa65d6e)
        case .jade:return (0xc0a16d,0x729c85)
        case .amethyst:return (0xae93bc,0x8b86c1)
        case .steel:return (0xbfc3c4,0x829aa4)
        case .sandstone:return (0xc0a275,0xb5bc93)
        }
    }
}

struct ControlPoint: Codable, Equatable {
    var x: Double
    var y: Double
    func sanitized() -> Self {
        .init(x: ControlProfile.limit(x, 0, 1, fallback: 0.5),
              y: ControlProfile.limit(y, 0, 1, fallback: 0.5))
    }
    // Fractions are measured in the available canvas, not device pixels.
    func center(width: Double, height: Double, diameter: Double) -> Self {
        guard width.isFinite, height.isFinite, diameter.isFinite, width > 0, height > 0 else {
            return .init(x: 0, y: 0)
        }
        let radius = max(0, diameter/2)
        let rx = min(radius,width/2), ry = min(radius,height/2)
        let p = sanitized()
        return .init(x: min(width-rx,max(rx,p.x*width)), y: min(height-ry,max(ry,p.y*height)))
    }
}

struct ControlInputOptions: Codable, Equatable {
    var sensitivity: Double = 1
    var deadZone: Double = 0.12
    var vibration: Bool = false
    var hideWithController: Bool = true
    var hidden: Set<String> = []
    var hybridHidden:Set<String>? // independent hybrid visibility
    var activeHidden:Set<String> {pc.mode == .hybrid ? (hybridHidden ?? PCKeyboardOptions.hybridDefaultHidden):hidden}
    mutating func setVisible(_ slot:String,_ visible:Bool) {
        guard ControlProfile.layoutSlots.contains(slot) else{return}
        var set=activeHidden
        if visible {set.remove(slot)} else {set.insert(slot)}
        if pc.mode == .hybrid {hybridHidden=set} else {hidden=set}
    }
    func movement(held:Set<String>,analog:ControlPoint)->ControlPoint {
        let pcVector=pc.movementVector(held)
        switch pc.mode {
        case .gamepad:return analog
        case .pc:return pcVector
        case .hybrid:
            let x=analog.x+pcVector.x,y=analog.y+pcVector.y,d=max(1,hypot(x,y))
            return .init(x:x/d,y:y/d)
        }
    }
    func logicalActions(_ held:Set<String>)->Set<String> {
        let gamepad=held.intersection(PCKeyboardOptions.controllerTargets)
        return pc.mode == .gamepad ? gamepad : gamepad.union(pc.mappedActions(held))
    }
    var camera: CameraLookOptions? // v1.2 migration
    var keyboard: PCKeyboardOptions? // v1.3 migration
    var pc:PCKeyboardOptions {(keyboard ?? PCKeyboardOptions()).sanitized()}
    var look:CameraLookOptions {(camera ?? CameraLookOptions()).sanitized()}
    func sanitized() -> Self {
        var p=self
        p.sensitivity=ControlProfile.limit(sensitivity,0.5,2,fallback:1)
        p.deadZone=ControlProfile.limit(deadZone,0,0.35,fallback:0.12)
        p.hidden=hidden.intersection(ControlProfile.layoutSlots)
        p.hybridHidden=hybridHidden?.intersection(ControlProfile.layoutSlots)
        p.camera=camera?.sanitized()
        p.keyboard=keyboard?.sanitized()
        return p
    }
    func joystick(x: Double,y: Double) -> ControlPoint {
        guard x.isFinite,y.isFinite else{return .init(x:0,y:0)}
        let config=sanitized(), radius=hypot(x,y)
        guard radius>config.deadZone else{return .init(x:0,y:0)}
        let magnitude=min(1,(radius-config.deadZone)/(1-config.deadZone)*config.sensitivity)
        return .init(x:x/radius*magnitude,y:y/radius*magnitude)
    }
}

struct ControlProfile: Codable, Identifiable, Equatable {
    static let imageSlots = ["A","B","X","Y","L","R","ZL","ZR","LS","RS",
                             "DLEFT","DUP","DRIGHT","DDOWN","PAUSE","MINUS","PLUS","GEAR","STICK_RING","STICK_KNOB"]
    static let gamepadSlots = ["ZL","L","ZR","R","Y","X","A","B","STICK"]
    static let layoutSlots = gamepadSlots+PCKeyboardOptions.slots
    static let maxProfiles = 8
    static let defaultPositions: [String:ControlPoint] = [
        "ZL": .init(x:0.10,y:0.14), "L": .init(x:0.10,y:0.38),
        "ZR": .init(x:0.93,y:0.14), "R": .init(x:0.93,y:0.39),
        "Y": .init(x:0.78,y:0.34), "X": .init(x:0.68,y:0.62),
        "A": .init(x:0.88,y:0.66), "B": .init(x:0.78,y:0.87),
        "STICK": .init(x:0.14,y:0.73)
    ]
    var id: UUID = UUID()
    var name: String = "Default"
    var theme: ControlTheme = .ember
    var scale: Double = 1
    var opacity: Double = 1
    var positions: [String:ControlPoint] = [:]
    var individualScale: [String:Double] = [:]
    var hybridPositions:[String:ControlPoint]?
    var hybridScale:[String:Double]?
    var options: ControlInputOptions? // optional for v1.1 profile migration
    var buttonStyles:ButtonStyleLibrary? // migration from v1.6
    var styles:ButtonStyleLibrary {(buttonStyles ?? ButtonStyleLibrary()).sanitized()}
    func controlLabel(_ slot:String)->String {styles.resolved(slot).label ?? layoutLabel(slot)}
    var input: ControlInputOptions { (options ?? ControlInputOptions()).sanitized() }
    var activeLayoutSlots:[String] {
        switch input.pc.mode {
        case .gamepad:return Self.gamepadSlots
        case .pc:return PCKeyboardOptions.slots
        case .hybrid:return Self.layoutSlots
        }
    }
    func layoutLabel(_ slot:String)->String {PCKeyboardOptions.slots.contains(slot) ? input.pc.label(slot) : slot}
    static func limit(_ value: Double, _ lo: Double, _ hi: Double, fallback: Double) -> Double {
        guard value.isFinite else { return fallback }
        return min(hi,max(lo,value))
    }
    static func safeName(_ raw: String) -> String {
        let cleaned=raw.trimmingCharacters(in:.whitespacesAndNewlines)
        return cleaned.isEmpty ? "Profile" : String(cleaned.prefix(32))
    }
    func sanitized() -> Self {
        var p=self
        p.name=Self.safeName(name)
        p.scale=Self.limit(scale,0.65,1.30,fallback:1)
        p.opacity=Self.limit(opacity,0.25,1,fallback:1)
        p.positions=positions.filter { Self.layoutSlots.contains($0.key) }.mapValues { $0.sanitized() }
        p.individualScale=individualScale.filter { Self.layoutSlots.contains($0.key) }
            .mapValues { Self.limit($0,0.75,1.25,fallback:1) }
        p.hybridPositions=hybridPositions?.filter{Self.layoutSlots.contains($0.key)}.mapValues{$0.sanitized()}
        p.hybridScale=hybridScale?.filter{Self.layoutSlots.contains($0.key)}.mapValues{Self.limit($0,0.75,1.25,fallback:1)}
        p.options=options?.sanitized()
        p.buttonStyles=buttonStyles?.sanitized()
        return p
    }
    func point(_ name: String) -> ControlPoint {
        if input.pc.mode == .hybrid {
            return (hybridPositions?[name] ?? Self.defaultPositions[name] ?? PCKeyboardOptions.hybridPositions[name]
                    ?? .init(x:0.5,y:0.5)).sanitized()
        }
        return (positions[name] ?? Self.defaultPositions[name] ?? PCKeyboardOptions.defaultPositions[name] ?? .init(x:0.5,y:0.5)).sanitized()
    }
    mutating func setPoint(_ name:String,_ p:ControlPoint) {
        if input.pc.mode == .hybrid {var saved=hybridPositions ?? [:];saved[name]=p;hybridPositions=saved}
        else {positions[name]=p}
    }
    func individual(_ name:String)->Double {
        let value=input.pc.mode == .hybrid ? hybridScale?[name] : individualScale[name]
        return Self.limit(value ?? 1,0.75,1.25,fallback:1)
    }
    mutating func setIndividual(_ name:String,_ scale:Double) {
        if input.pc.mode == .hybrid {var saved=hybridScale ?? [:];saved[name]=scale;hybridScale=saved}
        else {individualScale[name]=scale}
    }
    func multiplier(_ name: String) -> Double {
        Self.limit(scale,0.65,1.30,fallback:1) * individual(name)
    }
    func copy(named name: String) -> Self {
        var p=self; p.id=UUID();p.name=Self.safeName(name);return p.sanitized()
    }
    func reset() -> Self {
        var p=ControlProfile();p.id=id;p.name=name;return p
    }
}

struct ControlProfileLibrary: Codable, Equatable {
    var profiles: [ControlProfile]
    var selected: UUID
    static func initial() -> Self {
        let p=ControlProfile()
        return .init(profiles:[p],selected:p.id)
    }
    func sanitized() -> Self {
        var seen=Set<UUID>()
        let valid=Array(profiles.filter { seen.insert($0.id).inserted }.prefix(ControlProfile.maxProfiles)).map { $0.sanitized() }
        guard let first=valid.first else { return .initial() }
        return .init(profiles:valid,selected:valid.contains(where:{$0.id==selected}) ? selected : first.id)
    }
    static func decode(_ data: Data?) -> Self {
        guard let data, data.count<=64*1024, let raw=try? JSONDecoder().decode(Self.self,from:data) else {return .initial()}
        return raw.sanitized()
    }
    var active: ControlProfile { profiles.first(where:{$0.id==selected}) ?? profiles[0] }
    mutating func update(_ p: ControlProfile) {
        guard let i=profiles.firstIndex(where:{$0.id==p.id}) else {return}
        profiles[i]=p.sanitized()
    }
    mutating func add(_ p: ControlProfile) -> Bool {
        guard profiles.count<ControlProfile.maxProfiles, !profiles.contains(where:{$0.id==p.id}) else {return false}
        profiles.append(p.sanitized());selected=p.id;return true
    }
    mutating func select(_ id: UUID) {
        if profiles.contains(where:{$0.id==id}) {selected=id}
    }
    mutating func remove(_ id: UUID) -> Bool {
        guard profiles.count>1, let i=profiles.firstIndex(where:{$0.id==id}) else {return false}
        profiles.remove(at:i)
        if selected==id {selected=profiles[0].id}
        return true
    }
}

struct ProfilePackage: Codable {
    static let maxBytes=4*1024*1024
    var version=1
    var profile:ControlProfile
    var pngs:[String:Data]
    enum Failure: Error {case invalid}
    func encoded() throws -> Data {
        let d=try JSONEncoder().encode(self)
        guard d.count<=Self.maxBytes else{throw Failure.invalid}
        return d
    }
    static func decode(_ data:Data) throws -> Self {
        guard data.count<=maxBytes else{throw Failure.invalid}
        let p=try JSONDecoder().decode(Self.self,from:data)
        guard p.version==1,p.pngs.count<=ControlProfile.imageSlots.count,
              p.pngs.keys.allSatisfy({ControlProfile.imageSlots.contains($0)}) else{throw Failure.invalid}
        return p
    }
}
