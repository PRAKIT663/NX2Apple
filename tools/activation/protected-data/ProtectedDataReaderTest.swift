import Foundation

@main struct ProtectedDataReaderTest {
    static func main() throws {
        let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let file = directory.appendingPathComponent("example.nxdata")
        let plain = try Data(contentsOf: directory.appendingPathComponent("original.txt"))
        let key = Data((0..<32).map { UInt8($0) })
        let reader = try ProtectedDataReader(url: file, keyData: key)
        precondition(reader.size == UInt64(plain.count))
        let all = try reader.read(offset: 0, count: plain.count)
        precondition(all == plain)
        let part = try reader.read(offset: 5, count: 11)
        precondition(part == plain.subdata(in: 5..<16))
        do {
            _ = try ProtectedDataReader(url: file, keyData: Data(repeating: 255, count: 32))
            fatalError("Wrong key accepted")
        } catch {}
        do {
            _ = try reader.read(offset: reader.size, count: 1)
            fatalError("Out-of-range read accepted")
        } catch {}
        print("PASS: native Swift CryptoKit reads authenticated package and rejects wrong key and range")
    }
}
