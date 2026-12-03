import SwiftUI
import UIKit
import UniformTypeIdentifiers

@MainActor final class ControlProfileStore: ObservableObject {
    @Published private(set) var library: ControlProfileLibrary
    @Published private(set) var images: [String:UIImage] = [:]
    @Published var notice: String?
    private let defaults: UserDefaults
    private let storageKey = "original-control-profile-library-v1"
    private let files = FileManager.default

    init(defaults: UserDefaults = .standard) {
        self.defaults=defaults
        library=ControlProfileLibrary.decode(defaults.data(forKey:"original-control-profile-library-v1"))
        persist()
        reloadImages()
    }
    var active: ControlProfile { library.active }
    private func persist() {
        if let data=try? JSONEncoder().encode(library) {defaults.set(data,forKey:storageKey)}
    }
    private func folder(_ id: UUID, create: Bool=false) throws -> URL {
        let root=try files.url(for:.applicationSupportDirectory,in:.userDomainMask,appropriateFor:nil,create:true)
        let path=root.appendingPathComponent("OriginalControlProfiles",isDirectory:true)
            .appendingPathComponent(id.uuidString,isDirectory:true)
        if create {try files.createDirectory(at:path,withIntermediateDirectories:true)}
        return path
    }
    private func reloadImages() {
        var loaded: [String:UIImage]=[:]
        if let dir=try? folder(active.id) {
            for key in ControlProfile.imageSlots {
                let f=dir.appendingPathComponent(key+".png")
                if let image=UIImage(contentsOfFile:f.path) {loaded[key]=image}
            }
        }
        images=loaded
    }
    func update(_ change: (inout ControlProfile)->Void) {
        var next=active;change(&next);library.update(next);persist()
    }
    func select(_ id: UUID) {
        library.select(id);persist();reloadImages()
    }
    func duplicate(named raw: String) {
        guard !raw.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else {
            notice="กรุณาตั้งชื่อโปรไฟล์";return
        }
        let name=ControlProfile.safeName(raw)
        guard !library.profiles.contains(where:{$0.name.caseInsensitiveCompare(name) == .orderedSame}) else {
            notice="มีโปรไฟล์ชื่อนี้แล้ว";return
        }
        guard library.profiles.count<ControlProfile.maxProfiles else {notice="บันทึกได้สูงสุด 8 โปรไฟล์";return}
        let old=active, next=old.copy(named:name)
        do {
            let source=try folder(old.id)
            let target=try folder(next.id,create:true)
            do {
                for slot in ControlProfile.imageSlots {
                    let f=source.appendingPathComponent(slot+".png")
                    if files.fileExists(atPath:f.path) {try files.copyItem(at:f,to:target.appendingPathComponent(slot+".png"))}
                }
                guard library.add(next) else {try? files.removeItem(at:target);return}
                persist();reloadImages();notice="บันทึกโปรไฟล์แล้ว"
            } catch {try? files.removeItem(at:target);throw error}
        } catch {notice="บันทึกโปรไฟล์ไม่สำเร็จ"}
    }
    func importImage(_ url: URL, slot: String, profile: UUID) {
        guard ControlProfile.imageSlots.contains(slot),library.profiles.contains(where:{$0.id==profile}) else {return}
        do {
            let bytes=try RuntimeControlSkinPicker.normalize(url,slot:slot)
            try bytes.write(to:folder(profile,create:true).appendingPathComponent(slot+".png"),options:.atomic)
            if active.id==profile {reloadImages()}
            notice="นำเข้ารูป \(slot) สำเร็จ"
        } catch {notice="นำเข้าไม่สำเร็จ · PNG ไม่เกิน 4 MB และ 4096×4096"}
    }
    func exportProfile() throws -> ProfileDocument {
        let dir=try folder(active.id)
        var pngs:[String:Data]=[:]
        for slot in ControlProfile.imageSlots {
            let path=dir.appendingPathComponent(slot+".png")
            if files.fileExists(atPath:path.path) {
                let bytes=try Data(contentsOf:path)
                pngs[slot]=try ProfilePackage.validatedPNG(bytes)
            }
        }
        return ProfileDocument(data:try ProfilePackage(profile:active,pngs:pngs).encoded())
    }
    func importProfile(_ url:URL) {
        guard library.profiles.count<ControlProfile.maxProfiles else{notice="บันทึกได้สูงสุด 8 โปรไฟล์";return}
        let access=url.startAccessingSecurityScopedResource()
        defer {if access {url.stopAccessingSecurityScopedResource()}}
        do {
            let info=try url.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.fileSizeKey])
            guard info.isRegularFile==true,info.isSymbolicLink != true,
                  let size=info.fileSize,size>0,size<=ProfilePackage.maxBytes else{throw ProfilePackage.Failure.invalid}
            let package=try ProfilePackage.decode(Data(contentsOf:url))
            var safe:[String:Data]=[:]
            for (slot,bytes) in package.pngs {safe[slot]=try ProfilePackage.validatedPNG(bytes)}
            let original=ControlProfile.safeName(package.profile.name)
            var name=original,n=2
            while library.profiles.contains(where:{$0.name.caseInsensitiveCompare(name) == .orderedSame}) {
                name=String(original.prefix(25))+" "+String(n);n+=1
            }
            let profile=package.profile.copy(named:name)
            let target=try folder(profile.id,create:true)
            do {
                for (slot,bytes) in safe {try bytes.write(to:target.appendingPathComponent(slot+".png"),options:.atomic)}
                guard library.add(profile) else {throw ProfilePackage.Failure.invalid}
                persist();reloadImages();notice="นำเข้าโปรไฟล์พร้อมรูปปุ่มสำเร็จ"
            } catch {try? files.removeItem(at:target);throw error}
        } catch {notice="นำเข้าโปรไฟล์ไม่สำเร็จ · ไฟล์ JSON ไม่ถูกต้องหรือใหญ่เกิน 4 MB"}
    }
    func clearImage(_ slot: String) {
        guard ControlProfile.imageSlots.contains(slot) else {return}
        do {
            let f=try folder(active.id).appendingPathComponent(slot+".png")
            if files.fileExists(atPath:f.path) {try files.removeItem(at:f)}
            reloadImages()
        } catch {notice="คืนรูปเดิมไม่สำเร็จ"}
    }
    private func removeArt(_ id: UUID) throws {
        let dir=try folder(id)
        if files.fileExists(atPath:dir.path) {try files.removeItem(at:dir)}
    }
    func resetSelected() {
        do {
            try removeArt(active.id)
            library.update(active.reset());persist();reloadImages()
        } catch {notice="คืนค่าปุ่มไม่สำเร็จ"}
    }
    func deleteSelected() {
        guard library.profiles.count>1 else {return}
        do {
            let id=active.id
            try removeArt(id)
            _=library.remove(id);persist();reloadImages()
        } catch {notice="ลบโปรไฟล์ไม่สำเร็จ"}
    }
}

struct ControlArtwork: View {
    let name: String
    let theme: ControlTheme
    let imported: UIImage?
    private static let bundled:NSCache<NSString,UIImage> = {
        let c=NSCache<NSString,UIImage>()
        c.countLimit=64;c.totalCostLimit=6*1024*1024
        return c
    }()
    private func bundledImage()->UIImage? {
        guard let dir=theme.bundleDirectory else{return nil}
        let key=(theme.rawValue+"|"+name) as NSString
        if let cached=Self.bundled.object(forKey:key){return cached}
        let resources=Bundle(for:RuntimeControlHost.self)
        guard let url=resources.url(forResource:name,withExtension:"png",subdirectory:dir)
                ?? Bundle.main.url(forResource:name,withExtension:"png",subdirectory:dir),
              let image=UIImage(contentsOfFile:url.path) else{return nil}
        Self.bundled.setObject(image,forKey:key,cost:160*160*4)
        return image
    }
    var body: some View {
        if let image=imported ?? bundledImage() {
            Image(uiImage:image).resizable().scaledToFit()
        } else {
            GeometryReader { g in
                let s=min(g.size.width,g.size.height)
                let dark=theme == .dark
                let stroke=Color.white.opacity(dark ? 0.66 : 0.58)
                let fill=Color.black.opacity(dark ? 0.65 : 0.19)
                ZStack {
                    if name=="STICK_KNOB" {
                        Circle().fill(fill).overlay(Circle().strokeBorder(stroke,lineWidth:1.8))
                            .padding(s*0.16)
                    } else if name=="STICK_RING" {
                        Circle().fill(fill.opacity(0.35)).overlay(Circle().strokeBorder(stroke,lineWidth:1.5))
                            .padding(s*0.04)
                        Circle().strokeBorder(stroke.opacity(0.4),lineWidth:1).frame(width:s*0.32,height:s*0.32)
                    } else {
                        Circle().fill(fill).overlay(Circle().strokeBorder(stroke,lineWidth:1.5)).padding(s*0.05)
                        if let icon=["DLEFT":"chevron.left","DRIGHT":"chevron.right","DUP":"chevron.up","DDOWN":"chevron.down",
                                     "PLUS":"plus","MINUS":"minus","PAUSE":"pause.fill","GEAR":"gearshape.fill"][name] {
                            Image(systemName:icon).font(.system(size:s*0.33,weight:.medium))
                        } else {
                            Text(name).font(.system(size:s*0.29,weight:.semibold,design:.rounded))
                                .minimumScaleFactor(0.7).lineLimit(1)
                        }
                    }
                }.foregroundStyle(Color.white.opacity(0.95))
                    .frame(width:g.size.width,height:g.size.height)
            }
        }
    }
}

struct ControlThemeEditor: View {
    @ObservedObject var store: ControlProfileStore
    let beginPlacement: ()->Void
    @Environment(\.dismiss) private var dismiss
    @State private var profileName=""
    @State private var chosenSlot="A"
    @State private var chosenLayout="A"
    @State private var importer=false
    @State private var importingProfile=false
    @State private var exporting=false
    @State private var exportDocument=ProfileDocument(data:Data())
    @State private var exportName="Control-Profile"
    @State private var hiddenChoice="A"
    @State private var pcAction="PC_LMB"
    @State private var styleSlot="A"
    @AppStorage("original-performance-mode") private var performanceMode=PerformanceMode.automatic.rawValue
    @AppStorage("original-show-diagnostics") private var showDiagnostics=true
    @State private var pendingProfile: UUID?
    @State private var pendingSlot: String?
    @State private var confirmReset=false
    @State private var confirmDelete=false
    private let visibleArt=["A","B","X","Y","L","R","ZL","ZR","STICK_RING","STICK_KNOB"]
    private var selected: Binding<UUID> {Binding(get:{store.active.id},set:{store.select($0)})}
    private var theme: Binding<ControlTheme> {Binding(get:{store.active.theme},set:{v in store.update{$0.theme=v}})}
    private var size: Binding<Double> {Binding(get:{store.active.scale},set:{v in store.update{$0.scale=v}})}
    private var alpha: Binding<Double> {Binding(get:{store.active.opacity},set:{v in store.update{$0.opacity=v}})}
    private func inputBinding<T>(_ path:WritableKeyPath<ControlInputOptions,T>)->Binding<T> {
        Binding(get:{store.active.input[keyPath:path]},set:{value in
            store.update{p in var input=p.input;input[keyPath:path]=value;p.options=input}
        })
    }
    private func pcBinding<T>(_ path:WritableKeyPath<PCKeyboardOptions,T>)->Binding<T> {
        Binding(get:{store.active.input.pc[keyPath:path]},set:{value in
            store.update{p in
                var input=p.input;var pc=input.pc
                pc[keyPath:path]=value;input.keyboard=pc;p.options=input
            }
        })
    }
    private var layoutMode:Binding<ControlLayoutMode> {
        Binding(get:{store.active.input.pc.mode},set:{mode in
            store.update{p in
                var input=p.input;var pc=input.pc
                pc.setMode(mode);input.keyboard=pc;p.options=input
            }
        })
    }
    private var pcLabel:Binding<String> {
        Binding(get:{store.active.input.pc.label(pcAction)},set:{value in
            store.update{p in
                var input=p.input;var pc=input.pc
                pc.labels[pcAction]=value;input.keyboard=pc;p.options=input
            }
        })
    }
    private var pcTarget:Binding<String> {
        Binding(get:{store.active.input.pc.target(pcAction) ?? "A"},set:{value in
            store.update{p in
                var input=p.input;var pc=input.pc
                pc.targets[pcAction]=value;input.keyboard=pc;p.options=input
            }
        })
    }
    private func globalStyle<T>(_ key:WritableKeyPath<ButtonAppearance,T?>,fallback:T)->Binding<T> {
        Binding(get:{store.active.styles.defaults[keyPath:key] ?? fallback},set:{value in
            store.update{p in var library=p.styles;library.defaults[keyPath:key]=value;p.buttonStyles=library}
        })
    }
    private func slotStyle<T>(_ key:WritableKeyPath<ButtonAppearance,T?>)->Binding<T?> {
        Binding(get:{store.active.styles.slots[styleSlot]?[keyPath:key]},set:{value in
            store.update{p in
                var library=p.styles;var style=library.slots[styleSlot] ?? ButtonAppearance()
                style[keyPath:key]=value;library.slots[styleSlot]=style;p.buttonStyles=library
            }
        })
    }
    private var customStyleLabel:Binding<String> {
        Binding(get:{store.active.styles.slots[styleSlot]?.label ?? ""},set:{value in slotStyle(\.label).wrappedValue=value})
    }
    private var buttonAlpha:Binding<Double> {
        Binding(get:{store.active.styles.resolved(styleSlot).opacity ?? 1},set:{value in slotStyle(\.opacity).wrappedValue=value})
    }
    private func ensureActiveSelection() {
        let slots=store.active.activeLayoutSlots
        if !slots.contains(chosenLayout){chosenLayout=slots.first ?? "A"}
        if !slots.contains(hiddenChoice){hiddenChoice=slots.first ?? "A"}
        if !slots.contains(styleSlot) || styleSlot=="STICK" {styleSlot=slots.first(where:{$0 != "STICK"}) ?? "A"}
    }
    private func cameraBinding<T>(_ path:WritableKeyPath<CameraLookOptions,T>)->Binding<T> {
        Binding(get:{store.active.input.look[keyPath:path]},set:{value in
            store.update{p in
                var input=p.input;var camera=input.look
                camera[keyPath:path]=value;input.camera=camera;p.options=input
            }
        })
    }
    private func visibility(_ slot:String)->Binding<Bool> {
        Binding(get:{!store.active.input.activeHidden.contains(slot)},set:{visible in
            store.update{p in var input=p.input;input.setVisible(slot,visible);p.options=input}
        })
    }
    private var visibleButton:Binding<Bool> {visibility(hiddenChoice)}
    private var individual: Binding<Double> {
        Binding(get:{store.active.individual(chosenLayout)},set:{v in store.update{$0.setIndividual(chosenLayout,v)}})
    }
    private var appearanceSection: some View {
        Section("รูปทรงและสไตล์ปุ่ม") {
            Picker("รูปทรงทุกปุ่ม",selection:globalStyle(\.form,fallback:.theme)) {
                ForEach(ButtonForm.allCases){form in Text(form.title).tag(form)}
            }
            Picker("การแสดงผล",selection:globalStyle(\.content,fallback:.automatic)) {
                ForEach(ButtonContent.allCases){content in Text(content.title).tag(content)}
            }
            Picker("สีขอบทุกปุ่ม",selection:globalStyle(\.tint,fallback:.theme)) {
                ForEach(ButtonTint.allCases){tint in Text(tint.title).tag(tint)}
            }
            HStack(spacing:14) {
                StyledButtonArtwork(slot:styleSlot,profile:store.active,imported:store.images[styleSlot])
                    .frame(width:72,height:72)
                VStack(alignment:.leading) {
                    Text(store.active.controlLabel(styleSlot)).font(.headline)
                    Text(store.active.styles.resolved(styleSlot).form?.title ?? "รูปตามธีม").font(.caption).foregroundStyle(.secondary)
                }
            }
            DisclosureGroup("ปรับรูปทรงเฉพาะปุ่ม") {
                Picker("เลือกปุ่ม",selection:$styleSlot) {
                    ForEach(store.active.activeLayoutSlots.filter{$0 != "STICK"},id:\.self){slot in
                        Text(store.active.layoutLabel(slot)).tag(slot)
                    }
                }
                Picker("รูปทรง",selection:slotStyle(\.form)) {
                    Text("ใช้ค่าเริ่มต้น").tag(nil as ButtonForm?)
                    ForEach(ButtonForm.allCases){v in Text(v.title).tag(Optional(v))}
                }
                Picker("แสดงชื่อ / ไอคอน",selection:slotStyle(\.content)) {
                    Text("ใช้ค่าเริ่มต้น").tag(nil as ButtonContent?)
                    ForEach(ButtonContent.allCases){v in Text(v.title).tag(Optional(v))}
                }
                Picker("ไอคอน",selection:slotStyle(\.glyph)) {
                    Text("อัตโนมัติ").tag(nil as ControlGlyph?)
                    ForEach(ControlGlyph.allCases.filter{$0 != .automatic}){v in
                        if let icon=v.systemName {Label(v.title,systemImage:icon).tag(Optional(v))}
                        else{Text(v.title).tag(Optional(v))}
                    }
                }
                TextField("ป้ายชื่อใหม่ (ไม่เกิน 9 ตัว)",text:customStyleLabel)
                Picker("สีเฉพาะปุ่ม",selection:slotStyle(\.tint)) {
                    Text("ใช้ค่าเริ่มต้น").tag(nil as ButtonTint?)
                    ForEach(ButtonTint.allCases){v in Text(v.title).tag(Optional(v))}
                }
                VStack(alignment:.leading) {
                    Text("ความทึบเฉพาะปุ่ม \(Int((store.active.styles.resolved(styleSlot).opacity ?? 1)*100))%")
                    Slider(value:buttonAlpha,in:0.25...1,step:0.05)
                }
                Button("คืนสไตล์ปุ่มนี้") {
                    store.update{p in var library=p.styles;library.slots.removeValue(forKey:styleSlot);p.buttonStyles=library}
                }
            }
            Text("รูป PNG ที่นำเข้าจะยังใช้ภาพเดิม หากต้องการใช้รูปทรงใหม่ให้คืนรูปปุ่มก่อน การเปลี่ยนชื่อและไอคอนไม่เปลี่ยนคำสั่งจอย").font(.footnote).foregroundStyle(.secondary)
        }
    }
    var body: some View {
        NavigationStack {
            Form {
                Section("โปรไฟล์ · บันทึกอัตโนมัติ") {
                    Picker("โปรไฟล์ที่ใช้",selection:selected) {
                        ForEach(store.library.profiles) {p in Text(p.name).tag(p.id)}
                    }
                    HStack {
                        TextField("ชื่อโปรไฟล์ใหม่",text:$profileName).textInputAutocapitalization(.words)
                        Button("บันทึกสำเนา") {store.duplicate(named:profileName);profileName=""}
                            .disabled(store.library.profiles.count>=ControlProfile.maxProfiles)
                    }
                    HStack {
                        Button("ส่งออกโปรไฟล์") {
                            do {exportDocument=try store.exportProfile();exportName=store.active.name;exporting=true}
                            catch {store.notice="ส่งออกไม่สำเร็จ · ไฟล์โปรไฟล์ใหญ่เกิน 4 MB"}
                        }
                        Spacer()
                        Button("นำเข้าโปรไฟล์") {importingProfile=true;importer=true}
                            .disabled(store.library.profiles.count>=ControlProfile.maxProfiles)
                    }.buttonStyle(.borderless)
                    if store.library.profiles.count>1 {
                        Button("ลบโปรไฟล์นี้",role:.destructive){confirmDelete=true}
                    }
                }
                Section("รูปแบบการควบคุม") {
                    Picker("โหมด",selection:layoutMode) {
                        ForEach(ControlLayoutMode.allCases){mode in Text(mode.title).tag(mode)}
                    }
                    if store.active.input.pc.mode == .hybrid {
                        Text("ใช้ Analog และปุ่ม PC พร้อมกันได้ เลือกปุ่มด้านล่างได้อิสระ ตำแหน่งและขนาดรายปุ่มแยกจากสองโหมดเดิม").font(.footnote).foregroundStyle(.secondary)
                        DisclosureGroup("เลือกปุ่มที่ต้องการแสดง") {
                            ForEach(store.active.activeLayoutSlots,id:\.self){slot in
                                Toggle(store.active.layoutLabel(slot)+(PCKeyboardOptions.slots.contains(slot) ? " (PC)":" (จอย)"),isOn:visibility(slot))
                            }
                        }
                        Button("คืนค่าการแสดงปุ่ม Hybrid") {
                            store.update{p in var input=p.input;input.hybridHidden=nil;p.options=input}
                        }
                    }
                    if store.active.input.pc.mode != .gamepad {
                        Text("WASD หรือ Analog เดิน · ปัดจอหมุนกล้อง · ปุ่ม PC ส่งคำสั่งจอยที่เลือกไว้").font(.footnote).foregroundStyle(.secondary)
                        Picker("เลือกปุ่ม PC",selection:$pcAction) {
                            ForEach(PCKeyboardOptions.actions,id:\.self){slot in
                                Text(PCKeyboardOptions.defaultLabels[slot] ?? slot).tag(slot)
                            }
                        }
                        TextField("ชื่อบนปุ่ม",text:pcLabel).textInputAutocapitalization(.characters)
                        Picker("ส่งคำสั่งจอย",selection:pcTarget) {
                            ForEach(PCKeyboardOptions.controllerTargets,id:\.self){Text($0).tag($0)}
                        }
                        Text("เปลี่ยนป้ายและคำสั่งได้ตามเกมที่รองรับ ไม่ใช่การส่งคีย์ Windows โดยตรง").font(.footnote).foregroundStyle(.secondary)
                    }
                }
                Section("ธีมปุ่ม") {
                    Picker("เลือกธีม",selection:theme) {
                        ForEach(ControlTheme.allCases) {t in Text(t.title).tag(t)}
                    }
                    HStack(spacing:12) {
                        if store.active.input.pc.mode == .hybrid {
                            ForEach(["STICK_KNOB","A"],id:\.self) {slot in
                                ControlArtwork(name:slot,theme:store.active.theme,imported:store.images[slot])
                                    .frame(width:52,height:52).opacity(store.active.opacity)
                            }
                            ForEach(["PC_SPACE","PC_Q"],id:\.self) {slot in
                                PCKeycap(label:store.active.layoutLabel(slot),theme:store.active.theme,movement:false)
                                    .frame(width:52,height:52).opacity(store.active.opacity)
                            }
                        } else if store.active.input.pc.mode == .pc {
                            ForEach(["PC_W","PC_A","PC_S","PC_D"],id:\.self) {slot in
                                PCKeycap(label:store.active.layoutLabel(slot),theme:store.active.theme,movement:true)
                                    .frame(width:52,height:52).opacity(store.active.opacity)
                            }
                        } else {
                            ForEach(["A","B","X","Y"],id:\.self) {slot in
                                ControlArtwork(name:slot,theme:store.active.theme,imported:store.images[slot])
                                    .frame(width:52,height:52).opacity(store.active.opacity)
                            }
                        }
                    }.accessibilityLabel("ตัวอย่างปุ่ม")
                }
                appearanceSection
                Section("ขนาดและความโปร่งใส") {
                    VStack(alignment:.leading) {
                        Text("ขนาดรวม \(Int(store.active.scale*100))%")
                        Slider(value:size,in:0.65...1.30,step:0.05)
                    }
                    VStack(alignment:.leading) {
                        Text("ความทึบ \(Int(store.active.opacity*100))%")
                        Slider(value:alpha,in:0.25...1,step:0.05)
                    }
                    Picker("ปรับเฉพาะปุ่ม",selection:$chosenLayout) {
                        ForEach(store.active.activeLayoutSlots,id:\.self){Text(store.active.layoutLabel($0)).tag($0)}
                    }
                    VStack(alignment:.leading) {
                        Text("ขนาด \(store.active.layoutLabel(chosenLayout)) · \(Int(store.active.individual(chosenLayout)*100))%")
                        Slider(value:individual,in:0.75...1.25,step:0.05)
                    }
                    Button("ลากย้ายตำแหน่งปุ่ม") {dismiss();beginPlacement()}
                }
                Section("การตอบสนองและปุ่มที่แสดง") {
                    VStack(alignment:.leading) {
                        Text("ความไวของจอย \(Int(store.active.input.sensitivity*100))%")
                        Slider(value:inputBinding(\.sensitivity),in:0.5...2,step:0.05)
                    }
                    VStack(alignment:.leading) {
                        Text("Dead Zone · \(Int(store.active.input.deadZone*100))%")
                        Slider(value:inputBinding(\.deadZone),in:0...0.35,step:0.01)
                    }
                    Toggle("สั่นเมื่อแตะปุ่ม",isOn:inputBinding(\.vibration))
                    Toggle("ซ่อนปุ่มเมื่อเชื่อมต่อจอย",isOn:inputBinding(\.hideWithController))
                    Picker("เลือกปุ่ม",selection:$hiddenChoice) {
                        ForEach(store.active.activeLayoutSlots,id:\.self){Text(store.active.layoutLabel($0)).tag($0)}
                    }
                    Toggle("แสดงปุ่ม "+store.active.layoutLabel(hiddenChoice),isOn:visibleButton)
                }
                Section("ปัดจอควบคุมกล้อง") {
                    Picker("พื้นที่ปัดจอ",selection:cameraBinding(\.area)) {
                        ForEach(CameraSwipeArea.allCases){area in Text(area.title).tag(area)}
                    }
                    VStack(alignment:.leading) {
                        Text("ความไวกล้อง \(Int(store.active.input.look.sensitivity*100))%")
                        Slider(value:cameraBinding(\.sensitivity),in:0.5...2,step:0.05)
                    }
                    Toggle("กลับแกนซ้าย–ขวา",isOn:cameraBinding(\.invertX))
                    Toggle("กลับแกนขึ้น–ลง",isOn:cameraBinding(\.invertY))
                    Text("ลากในพื้นที่ว่างเพื่อหมุนกล้อง ไม่แย่งการกดปุ่มหรือจอยซ้าย").font(.footnote).foregroundStyle(.secondary)
                }
                Section("ประสิทธิภาพ · ค่าที่แนะนำ") {
                    Picker("โหมดประสิทธิภาพ",selection:$performanceMode) {
                        ForEach(PerformanceMode.allCases){mode in Text(mode.title).tag(mode.rawValue)}
                    }
                    Toggle("แสดง FPS จอ · RAM · อุณหภูมิ",isOn:$showDiagnostics)
                    Text("ค่าความละเอียดและ FPS เป็นเป้าหมายแนะนำ ไม่ได้เปลี่ยน renderer ของเกม").font(.footnote).foregroundStyle(.secondary)
                }
                Section("รูป PNG ของคุณ · โหมดจอย") {
                    Picker("ปุ่มที่ต้องการเปลี่ยน",selection:$chosenSlot) {
                        ForEach(visibleArt,id:\.self){Text($0).tag($0)}
                    }
                    HStack {
                        ControlArtwork(name:chosenSlot,theme:store.active.theme,imported:store.images[chosenSlot])
                            .frame(width:48,height:48)
                        Button("เลือกรูปจาก Files") {importingProfile=false;pendingProfile=store.active.id;pendingSlot=chosenSlot;importer=true}
                        Spacer()
                        Button("คืนรูปเดิม"){store.clearImage(chosenSlot)}
                            .disabled(store.images[chosenSlot]==nil)
                    }
                    Text("PNG ไม่เกิน 4 MB · บันทึกไว้เฉพาะโปรไฟล์นี้").font(.footnote).foregroundStyle(.secondary)
                }
                Section {
                    Button("คืนค่าธีม ขนาด ตำแหน่งและรูปปุ่ม",role:.destructive){confirmReset=true}
                }
                if let notice=store.notice {Section{Text(notice).foregroundStyle(.secondary)}}
            }
            .onAppear {ensureActiveSelection()}
            .onChange(of:store.active.id){_,_ in ensureActiveSelection()}
            .onChange(of:store.active.input.pc.mode){_,_ in ensureActiveSelection()}
            .navigationTitle("ปรับแต่งคอนโทรล")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {ToolbarItem(placement:.confirmationAction){Button("เสร็จสิ้น"){dismiss()}}}
            .fileImporter(isPresented:$importer,allowedContentTypes:importingProfile ? [.json] : [.png],allowsMultipleSelection:false) {result in
                defer {pendingProfile=nil;pendingSlot=nil;importingProfile=false}
                guard case let .success(urls)=result,let url=urls.first else{return}
                if importingProfile {store.importProfile(url)}
                else if let id=pendingProfile,let slot=pendingSlot {store.importImage(url,slot:slot,profile:id)}
            }
            .fileExporter(isPresented:$exporting,document:exportDocument,contentType:.json,defaultFilename:exportName) {result in
                if case .success=result {store.notice="ส่งออกโปรไฟล์สำเร็จ"}
            }
            .confirmationDialog("คืนค่าเริ่มต้นเฉพาะโปรไฟล์นี้?",isPresented:$confirmReset,titleVisibility:.visible) {
                Button("คืนค่า",role:.destructive){store.resetSelected()}
                Button("ยกเลิก",role:.cancel){}
            }
            .confirmationDialog("ลบโปรไฟล์ที่เลือกและรูปปุ่มของโปรไฟล์นี้?",isPresented:$confirmDelete,titleVisibility:.visible) {
                Button("ลบ",role:.destructive){store.deleteSelected()}
                Button("ยกเลิก",role:.cancel){}
            }
        }
    }
}
