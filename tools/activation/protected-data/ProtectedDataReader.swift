import Foundation
import CryptoKit

/// Read-only, authenticated access to a protected package of authorized data.
/// Supply a 32-byte key from an authorized activation session. Never bundle it.
public final class ProtectedDataReader {
    public enum Failure: Error { case invalidFormat, invalidKey, invalidRange, incomplete }
    private let handle: FileHandle
    private let lock = NSLock()
    private let header: Data
    private let key: SymmetricKey
    private let chunkSize: UInt64
    private let chunkCount: UInt64
    // Two verified blocks at most. Reader lock serializes random accesses.
    private var cache: [(index: UInt64, data: Data)] = []
    public let size: UInt64
    public let packageID: String

    public init(url: URL, keyData: Data) throws {
        guard keyData.count == 32 else { throw Failure.invalidKey }
        let f = try FileHandle(forReadingFrom: url)
        do {
            let h = try Self.exact(f, 44)
            guard h.prefix(8) == Data([78,88,68,65,84,65,49,0]) else { throw Failure.invalidFormat }
            let chunk = Self.integer(h, 8, 4)
            let size = Self.integer(h, 12, 8)
            guard chunk >= 4096 && chunk <= 4 * 1024 * 1024 else { throw Failure.invalidFormat }
            let count = max(1, size / chunk + (size % chunk == 0 ? 0 : 1))
            guard count <= 4294967296,
                  size <= UInt64.max - 44 - count * 16,
                  try f.seekToEnd() == 44 + size + count * 16
            else { throw Failure.invalidFormat }
            self.handle = f
            self.header = h
            self.key = SymmetricKey(data: keyData)
            self.chunkSize = chunk
            self.chunkCount = count
            self.size = size
            self.packageID = h[20..<36].map { String(format: "%02x", $0) }.joined()
            // Authenticate the header and first record, even if the file is empty.
            _ = try readChunk(0)
        } catch {
            try? f.close()
            throw error
        }
    }

    deinit { try? handle.close() }

    /// Bounded random access. No plaintext is written to disk.
    public func read(offset: UInt64, count: Int) throws -> Data {
        guard count >= 0, count <= 16 * 1024 * 1024,
              offset <= size, UInt64(count) <= size-offset else { throw Failure.invalidRange }
        lock.lock()
        defer { lock.unlock() }
        var position = offset
        var remaining = count
        var out = Data()
        out.reserveCapacity(count)
        while remaining > 0 {
            let index = position / chunkSize
            let within = Int(position % chunkSize)
            let data = try readChunk(index)
            let take = min(remaining, data.count-within)
            guard take > 0 else { throw Failure.incomplete }
            out.append(data.subdata(in: within..<(within+take)))
            remaining -= take
            position += UInt64(take)
        }
        return out
    }

    private func readChunk(_ index: UInt64) throws -> Data {
        guard index < chunkCount else { throw Failure.invalidRange }
        if let i = cache.firstIndex(where: { $0.index == index }) {
            let hit = cache.remove(at: i)
            cache.append(hit)
            return hit.data
        }
        let plainLength = Int(min(chunkSize, size-index*chunkSize))
        try handle.seek(toOffset: 44 + index*(chunkSize+16))
        let raw = try Self.exact(handle, plainLength+16)
        let counter = Self.bigEndian(UInt32(index))
        let nonce = try AES.GCM.Nonce(data: header.subdata(in: 36..<44) + counter)
        let aad = header + counter + Self.bigEndian(UInt32(plainLength))
        let box = try AES.GCM.SealedBox(nonce: nonce,
                                       ciphertext: raw.prefix(plainLength),
                                       tag: raw.suffix(16))
        let plain = try AES.GCM.open(box, using: key, authenticating: aad)
        cache.append((index, plain))
        if cache.count > 2 { cache.removeFirst() }
        return plain
    }

    private static func exact(_ f: FileHandle, _ count: Int) throws -> Data {
        var out = Data()
        while out.count < count {
            guard let next = try f.read(upToCount: count-out.count), !next.isEmpty else { throw Failure.incomplete }
            out.append(next)
        }
        return out
    }
    private static func integer(_ data: Data, _ offset: Int, _ count: Int) -> UInt64 {
        data[offset..<(offset+count)].reduce(0) { ($0 << 8) | UInt64($1) }
    }
    private static func bigEndian(_ value: UInt32) -> Data {
        Data([UInt8(truncatingIfNeeded: value>>24), UInt8(truncatingIfNeeded: value>>16),
              UInt8(truncatingIfNeeded: value>>8), UInt8(truncatingIfNeeded: value)])
    }
}
