import Foundation

@main struct ControlProfilesTest {
    static func require(_ condition: @autoclosure () -> Bool, _ name: String) {
        guard condition() else { fatalError("FAIL: " + name) }
    }
    static func main() throws {
        var lib=ControlProfileLibrary.initial()
        let original=lib.active.id
        var changed=lib.active
        changed.theme = .dark
        changed.scale=2
        changed.opacity=0
        changed.positions["A"] = .init(x:-1,y:2)
        changed.positions["unknown"] = .init(x:0,y:0)
        changed.individualScale["A"] = 2
        changed.individualScale["STICK"] = .nan
        lib.update(changed)
        require(lib.active.scale==1.30 && lib.active.opacity==0.25,"range clamp")
        require(lib.active.point("A")==ControlPoint(x:0,y:1),"coordinate clamp")
        require(lib.active.positions["unknown"]==nil,"unknown slot discarded")
        require(lib.active.individualScale["A"]==1.25 && lib.active.individualScale["STICK"]==1,"individual size sanitation")
        let c=lib.active.point("A").center(width:800,height:250,diameter:80)
        require(c==ControlPoint(x:40,y:210),"visible on canvas")
        require(ControlPoint(x:0,y:1).center(width:20,height:30,diameter:80)==ControlPoint(x:10,y:15),"small canvas")
        let copy=lib.active.copy(named:" Custom ")
        require(lib.add(copy) && copy.id != original && lib.active.name=="Custom","copy profile")
        require(lib.active.theme == .dark && lib.active.point("A")==ControlPoint(x:0,y:1),"copy settings")
        lib.update(lib.active.reset())
        require(lib.active.theme == .ember && lib.active.scale==1 && lib.active.positions.isEmpty,"reset only selected")
        lib.select(original)
        require(lib.active.theme == .dark,"other profile retained")
        let data=try JSONEncoder().encode(lib)
        let restored=ControlProfileLibrary.decode(data)
        require(restored==lib,"persistent round trip")
        require(ControlProfileLibrary.decode(Data("bad".utf8)).profiles.count==1,"invalid data fallback")
        var dup=lib;dup.profiles.append(dup.profiles[0]);dup.selected=UUID()
        require(dup.sanitized().profiles.count==2 && dup.sanitized().selected==original,"dedupe and selection recovery")
        require(lib.remove(copy.id) && !lib.remove(original),"keep at least one profile")
        for n in 1..<ControlProfile.maxProfiles { require(lib.add(lib.active.copy(named:"P\(n)")),"add profile") }
        require(!lib.add(lib.active.copy(named:"overflow")),"profile limit")
        print("PASS: reusable control profile bounds, per-button position/size, selection, copy/reset, persistence and profile limits")
    }
}
