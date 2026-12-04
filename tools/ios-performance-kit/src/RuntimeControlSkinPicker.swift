import UIKit
import ImageIO
import UniformTypeIdentifiers

/// App-owned artwork only: users select one PNG for a known button.
/// Normalizes the image before saving; the imported file is never executed.
final class RuntimeControlSkinPicker: NSObject, UIDocumentPickerDelegate {
    static let shared = RuntimeControlSkinPicker()
    static let slots = ["A","B","X","Y","L","R","ZL","ZR","LS","RS","DLEFT","DUP","DRIGHT","DDOWN",
                        "PAUSE","MINUS","PLUS","GEAR","STICK_RING","STICK_KNOB"]
    private var pending: String?
    private enum ImportFailure: Error { case invalidImage, invalidSlot, tooLarge }
    private static let changed = Notification.Name("RuntimeControlSkinChanged")

    private static func folder() throws -> URL {
        let base = try FileManager.default.url(for:.applicationSupportDirectory,in:.userDomainMask,appropriateFor:nil,create:true)
        let dir = base.appendingPathComponent("RuntimeControlSkin",isDirectory:true)
        try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        return dir
    }
    static func normalize(_ source: URL, slot: String) throws -> Data {
        guard slots.contains(slot) else { throw ImportFailure.invalidSlot }
        let hasAccess = source.startAccessingSecurityScopedResource()
        defer { if hasAccess { source.stopAccessingSecurityScopedResource() } }
        let info = try source.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.fileSizeKey])
        guard info.isRegularFile == true, info.isSymbolicLink != true,
              let bytes = info.fileSize, bytes > 0, bytes <= 4*1024*1024 else { throw ImportFailure.tooLarge }
        let data = try Data(contentsOf:source)
        guard data.count <= 4*1024*1024,
              let image = CGImageSourceCreateWithData(data as CFData,[kCGImageSourceShouldCache:false] as CFDictionary),
              CGImageSourceGetCount(image)==1,
              let type = CGImageSourceGetType(image), type as String == UTType.png.identifier,
              let props = CGImageSourceCopyPropertiesAtIndex(image,0,nil) as? [CFString:Any],
              let w = props[kCGImagePropertyPixelWidth] as? Int,
              let h = props[kCGImagePropertyPixelHeight] as? Int,
              w>0,h>0,w<=4096,h<=4096,
              let thumb=CGImageSourceCreateThumbnailAtIndex(image,0,[
                kCGImageSourceCreateThumbnailFromImageAlways:true,
                kCGImageSourceCreateThumbnailWithTransform:true,
                kCGImageSourceThumbnailMaxPixelSize:160,
                kCGImageSourceShouldCacheImmediately:true] as CFDictionary)
        else { throw ImportFailure.invalidImage }
        let f=UIGraphicsImageRendererFormat(); f.scale=1; f.opaque=false
        let img=UIImage(cgImage:thumb)
        let rendered=UIGraphicsImageRenderer(size:CGSize(width:160,height:160),format:f).image { _ in
            let scale=min(160/img.size.width,160/img.size.height)
            let sz=CGSize(width:img.size.width*scale,height:img.size.height*scale)
            img.draw(in:CGRect(x:(160-sz.width)/2,y:(160-sz.height)/2,width:sz.width,height:sz.height))
            // Keep hardware button identifiers readable even if a custom image has no label.
            if ["A","B","X","Y","L","R","ZL","ZR","LS","RS"].contains(slot) {
                let badge=CGRect(x:110,y:128,width:43,height:25)
                UIColor(white:0.06,alpha:0.88).setFill(); UIBezierPath(roundedRect:badge,cornerRadius:7).fill()
                let attr:[NSAttributedString.Key:Any]=[.font:UIFont.systemFont(ofSize:17,weight:.semibold),.foregroundColor:UIColor(white:0.94,alpha:1)]
                let label=slot as NSString, size=label.size(withAttributes:attr)
                label.draw(at:CGPoint(x:badge.midX-size.width/2,y:badge.midY-size.height/2),withAttributes:attr)
            }
        }
        guard let png=rendered.pngData(),png.count<=1024*1024 else { throw ImportFailure.invalidImage }
        return png
    }
    private func front() -> UIViewController? {
        let scenes=UIApplication.shared.connectedScenes.compactMap{$0 as? UIWindowScene}
        guard var vc=scenes.first(where:{$0.activationState == .foregroundActive})?.windows.first(where:{$0.isKeyWindow})?.rootViewController else { return nil }
        while let next=vc.presentedViewController { vc=next }
        return vc
    }
    private func show(_ text: String) {
        DispatchQueue.main.async { [weak self] in
            guard let vc=self?.front(), !vc.isBeingDismissed else { return }
            let a=UIAlertController(title:"Touch controls",message:text,preferredStyle:.alert)
            a.addAction(UIAlertAction(title:"OK",style:.default)); vc.present(a,animated:true)
        }
    }
    private func open(_ slot: String) {
        guard pending == nil, Self.slots.contains(slot), let vc=front(), !vc.isBeingDismissed else { return }
        pending=slot
        let picker=UIDocumentPickerViewController(forOpeningContentTypes:[.png],asCopy:true)
        picker.delegate=self; picker.allowsMultipleSelection=false
        vc.present(picker,animated:true)
    }
    func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) { pending=nil }
    func documentPicker(_ controller: UIDocumentPickerViewController,didPickDocumentsAt urls:[URL]) {
        guard let slot=pending, let file=urls.first else { pending=nil; return }
        pending=nil
        do {
            let png=try Self.normalize(file,slot:slot)
            try png.write(to:Self.folder().appendingPathComponent(slot+".png"),options:.atomic)
            NotificationCenter.default.post(name:Self.changed,object:nil)
        } catch { show("Import failed. Select a valid PNG (up to 4 MB).") }
    }
    private func confirmReset() {
        guard let vc=front() else { return }
        let a=UIAlertController(title:"Reset imported artwork",message:"Remove only the imported button images and restore the selected theme.",preferredStyle:.alert)
        a.addAction(UIAlertAction(title:"Cancel",style:.cancel))
        a.addAction(UIAlertAction(title:"Reset",style:.destructive){ _ in
            do {
                let folder=try Self.folder()
                for slot in Self.slots {
                    let url=folder.appendingPathComponent(slot+".png")
                    if FileManager.default.fileExists(atPath:url.path) { try FileManager.default.removeItem(at:url) }
                }
                NotificationCenter.default.post(name:Self.changed,object:nil)
            } catch { self.show("Some imported images could not be reset.") }
        })
        vc.present(a,animated:true)
    }
    func makeMenu() -> UIMenu {
        let groups:[[String]]=[["A","B","X","Y"],["L","R","ZL","ZR","LS","RS"],["DLEFT","DUP","DRIGHT","DDOWN"],
                               ["STICK_RING","STICK_KNOB"],["PLUS","MINUS","GEAR"]]
        let titles=["Face buttons","Shoulder buttons","D-pad","Stick","Menu"]
        var children:[UIMenuElement]=[]
        for (title,group) in zip(titles,groups) {
            let actions=group.map { slot in UIAction(title:slot){ _ in DispatchQueue.main.async{ self.open(slot) } } }
            children.append(UIMenu(title:title,children:actions))
        }
        children.append(UIAction(title:"Reset imported artwork",attributes:.destructive){ _ in DispatchQueue.main.async{self.confirmReset()} })
        return UIMenu(title:"Import button PNG artwork",children:children)
    }
}
