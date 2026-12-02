import Foundation

@_silgen_name("nxpa_register")
private func registerArchive(_ logical: UnsafePointer<CChar>, _ encrypted: UnsafePointer<CChar>, _ handle: UInt64) -> Int32
@_silgen_name("nxpa_require_protected")
private func requireProtectedArchives() -> Int32
@_silgen_name("nxpa_clear")
private func clearArchives() -> Int32

/// Application-facing integration point for the protected release manifest.
/// Applications call this after their existing activation check succeeds.
/// The collection must outlive every mounted archive and must be the only
/// active protected collection in a process.
@MainActor
@objc public final class ProtectedArchiveCollection: NSObject {
    enum Failure: Error { case malformedManifest }
    struct Entry: Decodable {
        let originalName: String
        let file: String
        let packageId: String
        let plaintextBytes: UInt64
    }
    private struct Manifest: Decodable {
        let format: String
        let app: String
        let files: [Entry]
    }
    private struct Resource {
        let entry: Entry
        let logical: URL
        let encrypted: URL
    }
    private let resources: [Resource]
    private let opener: (URL, Entry) async throws -> ProtectedDataSession
    private var accesses: [ProtectedDataAccess] = []
    private var opened = false
    private var opening = false
    private var generation: UInt64 = 0
    private var lostHandler: (() -> Void)?

    @objc public convenience init(manifestURL: URL, endpoint: URL,
                                  appID: String, installationToken: String) throws {
        try self.init(manifestURL: manifestURL, appID: appID, opener: { file, entry in
            let session = try await ProtectedDataSession.open(file: file, endpoint: endpoint,
                        game: appID, installationToken: installationToken)
            guard session.packageID == entry.packageId, session.size == entry.plaintextBytes
            else { throw Failure.malformedManifest }
            return session
        })
    }

    // Internal injection is only for the original-data preflight.
    init(manifestURL: URL, appID: String,
         opener: @escaping (URL, Entry) async throws -> ProtectedDataSession) throws {
        guard manifestURL.isFileURL else { throw Failure.malformedManifest }
        let reader = try FileHandle(forReadingFrom: manifestURL)
        defer { try? reader.close() }
        let data = try reader.read(upToCount: 1_048_577) ?? Data()
        guard data.count <= 1_048_576 else { throw Failure.malformedManifest }
        let manifest = try JSONDecoder().decode(Manifest.self, from: data)
        guard manifest.format == "NXDATA1", manifest.app == appID,
              (1...64).contains(manifest.files.count) else { throw Failure.malformedManifest }
        let root = manifestURL.deletingLastPathComponent().resolvingSymlinksInPath().standardizedFileURL
        var items: [Resource] = []
        var names = Set<String>(), ids = Set<String>()
        for entry in manifest.files {
            let parts = entry.originalName.split(separator: "/", omittingEmptySubsequences: false)
            guard !parts.isEmpty, !entry.originalName.contains("\\"),
                  !entry.originalName.contains("\0"),
                  parts.allSatisfy({ !($0.isEmpty || $0 == "." || $0 == "..") }),
                  entry.file == "data/" + entry.originalName + ".nxdata",
                  entry.packageId.range(of: "^[a-f0-9]{32}$", options: .regularExpression) != nil,
                  names.insert(entry.originalName).inserted,
                  ids.insert(entry.packageId).inserted else { throw Failure.malformedManifest }
            let logical = root.appendingPathComponent("data/" + entry.originalName).standardizedFileURL
            let encrypted = root.appendingPathComponent(entry.file).standardizedFileURL
            let resolved = encrypted.resolvingSymlinksInPath()
            guard encrypted.path.hasPrefix(root.path + "/"),
                  resolved.path == encrypted.path,
                  !FileManager.default.fileExists(atPath: logical.path),
                  try encrypted.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile == true
            else { throw Failure.malformedManifest }
            items.append(Resource(entry: entry, logical: logical, encrypted: encrypted))
        }
        self.resources = items
        self.opener = opener
        super.init()
    }

    /// On success, all manifest entries have authenticated native handles.
    /// Until then no native consumer should open any of these logical paths.
    @objc public func authorize(_ completion: @escaping (Bool) -> Void,
                                onAccessLost: @escaping () -> Void) {
        guard !opened, !opening, requireProtectedArchives() != 0,
              clearArchives() != 0 else { completion(false); return }
        generation &+= 1
        let request = generation
        opening = true
        lostHandler = onAccessLost
        Task { @MainActor in
            for resource in resources {
                guard self.generation == request, self.opening else { completion(false); return }
                let openResource = self.opener
                let access = ProtectedDataAccess(opener: {
                    let session = try await openResource(resource.encrypted, resource.entry)
                    guard session.packageID == resource.entry.packageId,
                          session.size == resource.entry.plaintextBytes else { throw Failure.malformedManifest }
                    return session
                })
                self.accesses.append(access)
                let handle: UInt64 = await withCheckedContinuation { c in
                    access.authorize({ c.resume(returning: $0) },
                                     onAccessLost: { [weak self] in
                                        Task { @MainActor in self?.loseAccess(request) }
                                     })
                }
                guard self.generation == request, self.opening, handle != 0 else {
                    if self.generation == request { self.close() }
                    completion(false); return
                }
                let ok = resource.logical.path.withCString { logical in
                    resource.encrypted.path.withCString { encrypted in
                        registerArchive(logical, encrypted, handle)
                    }
                }
                guard ok != 0 else { self.close(); completion(false); return }
            }
            self.opening = false
            self.opened = true
            completion(true)
        }
    }

    /// Returns a virtual read-only filename for the connected archive reader.
    @objc public func logicalPath(forOriginalName name: String) -> String? {
        guard opened else { return nil }
        return resources.first(where: { $0.entry.originalName == name })?.logical.path
    }

    private func loseAccess(_ request: UInt64) {
        guard request == generation else { return }
        let wasOpened = opened, callback = lostHandler
        close()
        // The application must promptly stop native consumers and release mappings.
        if wasOpened { callback?() }
    }

    /// Close after stopping the native consumer; during revocation, handles
    /// are invalidated immediately even if native descriptors still exist.
    @objc public func close() {
        generation &+= 1
        let previous = accesses
        accesses.removeAll()
        opened = false
        opening = false
        lostHandler = nil
        previous.forEach { $0.close() }
        _ = clearArchives() // Can return busy until the native reader releases its descriptors.
    }
}
