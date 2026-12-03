import SwiftUI
import UIKit
import ImageIO
import UniformTypeIdentifiers

extension ProfilePackage {
    // Only accept single small PNG images. Decode and re-encode safely.
    static func validatedPNG(_ data:Data) throws -> Data {
        guard data.count<=1024*1024,
              let src=CGImageSourceCreateWithData(data as CFData,nil),
              CGImageSourceGetCount(src)==1,
              let type=CGImageSourceGetType(src),type as String==UTType.png.identifier,
              let props=CGImageSourceCopyPropertiesAtIndex(src,0,nil) as? [CFString:Any],
              props[kCGImagePropertyPixelWidth] as? Int==160,
              props[kCGImagePropertyPixelHeight] as? Int==160,
              let image=CGImageSourceCreateImageAtIndex(src,0,nil),
              let safe=UIImage(cgImage:image).pngData(),safe.count<=1024*1024 else {throw Failure.invalid}
        return safe
    }
}
struct ProfileDocument: FileDocument {
    static var readableContentTypes:[UTType] {[.json]}
    var data:Data
    init(data:Data){self.data=data}
    init(configuration:ReadConfiguration)throws {
        guard let data=configuration.file.regularFileContents,data.count<=ProfilePackage.maxBytes else {throw ProfilePackage.Failure.invalid}
        self.data=data
    }
    func fileWrapper(configuration:WriteConfiguration)throws->FileWrapper {FileWrapper(regularFileWithContents:data)}
}
