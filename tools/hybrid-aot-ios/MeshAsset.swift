import Foundation

struct SceneVertex {
    let position: SIMD4<Float>
    let normal: SIMD4<Float>
    let color: SIMD4<Float>
}

struct MeshAsset {
    let vertices: [SceneVertex]
    let indices: [UInt16]
    let sourceBytes: Int

    private struct Document: Decodable {
        let version: Int
        let vertices: [[Float]]
        let indices: [Int]
    }

    static let maxBytes = 64 * 1024

    static func load(url: URL) throws -> MeshAsset {
        let size = try url.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? -1
        guard size > 0 && size <= maxBytes else { throw issue("Asset size outside limit") }
        return try decode(Data(contentsOf: url))
    }

    static func decode(_ data: Data) throws -> MeshAsset {
        guard !data.isEmpty && data.count <= maxBytes else { throw issue("Asset size outside limit") }
        let doc = try JSONDecoder().decode(Document.self, from: data)
        guard doc.version == 1, (3...256).contains(doc.vertices.count),
              (3...1536).contains(doc.indices.count), doc.indices.count % 3 == 0
        else { throw issue("Asset version or counts invalid") }
        let vertices = try doc.vertices.map { row -> SceneVertex in
            guard row.count == 9, row.allSatisfy({ $0.isFinite }),
                  row[0..<3].allSatisfy({ abs($0) <= 2 }),
                  row[3..<6].allSatisfy({ abs($0) <= 1 }),
                  row[6..<9].allSatisfy({ (0...1).contains($0) })
            else { throw issue("Vertex outside allowed range") }
            let n2 = row[3]*row[3] + row[4]*row[4] + row[5]*row[5]
            guard n2 >= 0.99 && n2 <= 1.01 else { throw issue("Normal must be unit length") }
            return SceneVertex(position: SIMD4(row[0], row[1], row[2], 1),
                               normal: SIMD4(row[3], row[4], row[5], 0),
                               color: SIMD4(row[6], row[7], row[8], 1))
        }
        guard doc.indices.allSatisfy({ $0 >= 0 && $0 < vertices.count })
        else { throw issue("Index outside vertex buffer") }
        return MeshAsset(vertices: vertices, indices: doc.indices.map { UInt16($0) }, sourceBytes: data.count)
    }

    private static func issue(_ text: String) -> NSError {
        NSError(domain: "MeshAsset", code: 1, userInfo: [NSLocalizedDescriptionKey: text])
    }
}
