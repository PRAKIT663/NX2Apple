import Foundation

// Native bridge: an authorized session gets an opaque, process-local handle.
// The C host never receives the key. The registry handles stale handles safely.
public enum ProtectedDataNativeBridge {
    private static let lock = NSLock()
    private static var sessions: [UInt64: ProtectedDataSession] = [:]
    private static var next: UInt64 = 1

    public static func retain(_ session: ProtectedDataSession) -> UInt64 {
        lock.lock()
        defer { lock.unlock() }
        guard sessions.count < 64, next != UInt64.max else { return 0 }
        let handle = next
        next += 1
        sessions[handle] = session
        return handle
    }

    fileprivate static func lookup(_ handle: UInt64) -> ProtectedDataSession? {
        lock.lock(); defer { lock.unlock() }
        return sessions[handle]
    }
    fileprivate static func close(_ handle: UInt64) {
        lock.lock(); defer { lock.unlock() }
        sessions.removeValue(forKey: handle)
    }
}

@_cdecl("nxpd_size")
public func nxpd_size(_ handle: UInt64, _ output: UnsafeMutablePointer<UInt64>?) -> Int32 {
    guard let output, let session = ProtectedDataNativeBridge.lookup(handle) else { return -1 }
    output.pointee = session.size
    return 0
}

@_cdecl("nxpd_read")
public func nxpd_read(_ handle: UInt64, _ offset: UInt64,
                      _ output: UnsafeMutableRawPointer?, _ count: Int32) -> Int32 {
    guard count >= 0, count <= 16 * 1024 * 1024,
          (count == 0 || output != nil),
          let session = ProtectedDataNativeBridge.lookup(handle) else { return -1 }
    do {
        let bytes = try session.read(offset: offset, count: Int(count))
        if let output, count > 0 {
            bytes.copyBytes(to: output.assumingMemoryBound(to: UInt8.self), count: bytes.count)
        }
        return Int32(bytes.count)
    } catch ProtectedDataSession.Failure.expired {
        ProtectedDataNativeBridge.close(handle)
        return -2
    } catch {
        return -1
    }
}

@_cdecl("nxpd_close")
public func nxpd_close(_ handle: UInt64) {
    ProtectedDataNativeBridge.close(handle)
}
