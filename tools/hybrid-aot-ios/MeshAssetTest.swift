import Foundation

@main
struct MeshAssetTest {
    static func main() throws {
        let assetURL = URL(fileURLWithPath: CommandLine.arguments[1])
        let data = try Data(contentsOf: assetURL)
        let mesh = try MeshAsset.load(url: assetURL)
        precondition(mesh.vertices.count == 24 && mesh.indices.count == 36)
        precondition(MemoryLayout<SceneVertex>.stride == 48)
        let parsed = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        func reject(_ input: Data) {
            do {
                _ = try MeshAsset.decode(input)
                fatalError("Invalid fixture accepted")
            } catch { }
        }
        var bad = parsed
        bad["indices"] = [0, 999, 1]
        reject(try JSONSerialization.data(withJSONObject: bad))
        bad = parsed
        bad["version"] = 2
        reject(try JSONSerialization.data(withJSONObject: bad))
        bad = parsed
        var verts = bad["vertices"] as! [[Double]]
        verts[0][0] = 100
        bad["vertices"] = verts
        reject(try JSONSerialization.data(withJSONObject: bad))
        reject(Data(repeating: 0, count: MeshAsset.maxBytes + 1))
        reject(Data())
        print("V8 mesh file: 24 vertices, 12 triangles, 5 rejection checks PASS")
    }
}
