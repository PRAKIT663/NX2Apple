import Foundation

@_silgen_name("nxpa_archive_integration_test")
private func nativeArchiveTest(_ handle: UInt64, _ path: UnsafePointer<CChar>) -> Int32
@_silgen_name("nxpa_archive_consumer_test")
private func nativeConsumerTest(_ path: UnsafePointer<CChar>) -> Int32
@_silgen_name("nxpa_archive_denied_test")
private func nativeDeniedTest(_ path: UnsafePointer<CChar>) -> Int32

private final class OriginalFixtureService: URLProtocol, @unchecked Sendable {
    override class func canInit(with request: URLRequest) -> Bool { request.url?.host == "example.invalid" }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        do {
            guard let url=request.url, url.path=="/data-key", request.httpMethod=="POST" else {
                throw URLError(.badURL)
            }
            var bytes=request.httpBody ?? Data()
            if bytes.isEmpty, let stream=request.httpBodyStream {
                stream.open(); defer { stream.close() }
                var buffer=[UInt8](repeating:0,count:4096)
                while stream.hasBytesAvailable {
                    let n=stream.read(&buffer,maxLength:buffer.count)
                    if n<=0 { break }; bytes.append(contentsOf:buffer.prefix(n))
                }
            }
            guard let body=try JSONSerialization.jsonObject(with:bytes) as? [String:Any],
                  body["game"] as? String=="demo",
                  let id=body["packageId"] as? String,
                  body["activationCode"]==nil else { throw URLError(.cannotParseResponse) }
            let allowed=body["installationToken"] as? String==String(repeating:"a",count:64)
            let reply:[String:Any]=allowed ?
                ["allowed":true,"packageId":id,
                 "keyHex":(0..<32).map{String(format:"%02x",$0)}.joined(),
                 "expiresAt":Int64(Date().timeIntervalSince1970)+300] : ["error":"not_authorized"]
            let response=HTTPURLResponse(url:url,statusCode:allowed ? 200:403,
                httpVersion:"HTTP/1.1",headerFields:["Cache-Control":"no-store"])!
            client?.urlProtocol(self,didReceive:response,cacheStoragePolicy:.notAllowed)
            client?.urlProtocol(self,didLoad:try JSONSerialization.data(withJSONObject:reply))
            client?.urlProtocolDidFinishLoading(self)
        } catch { client?.urlProtocol(self,didFailWithError:error) }
    }
}

@main struct ProtectedArchiveIntegrationTest {
    static func open(_ file: URL, token: String) async throws -> ProtectedDataSession {
        let config=URLSessionConfiguration.ephemeral
        config.protocolClasses=[OriginalFixtureService.self]
        return try await ProtectedDataSession.open(file:file,endpoint:URL(string:"https://example.invalid")!,
                    game:"demo",installationToken:token,configuration:config)
    }
    @MainActor static func main() async throws {
        let fixture=URL(fileURLWithPath:CommandLine.arguments[1],isDirectory:true)
        let archive=fixture.appendingPathComponent("data/archive.img.nxdata")
        let manifest=fixture.appendingPathComponent("manifest.json")
        let token=String(repeating:"a",count:64)
        let session=try await open(archive,token:token)
        let handle=ProtectedDataNativeBridge.retain(session)
        precondition(handle != 0)
        let rc=archive.path.withCString{nativeArchiveTest(handle,$0)}
        precondition(rc==0,"Native archive integration failed: \(rc)")
        print("PASS: CryptoKit-authenticated original archive decoded by the existing generic index and mapping reader")
        // Exercise all-manifest authorization with the existing token, no extra code.
        let collection=try ProtectedArchiveCollection(manifestURL:manifest,appID:"demo",
                    opener:{ file,_ in try await open(file,token:token) })
        let ok:Bool=await withCheckedContinuation{ c in
            collection.authorize({c.resume(returning:$0)},onAccessLost:{})
        }
        precondition(ok)
        guard let path=collection.logicalPath(forOriginalName:"archive.img") else {fatalError("Missing authorized logical path")}
        precondition(path.withCString{nativeConsumerTest($0)}==0)
        collection.close()
        precondition(collection.logicalPath(forOriginalName:"archive.img")==nil)
        precondition(path.withCString{nativeDeniedTest($0)}==0)
        let denied=try ProtectedArchiveCollection(manifestURL:manifest,appID:"demo",
                  opener:{ file,_ in try await open(file,token:String(repeating:"b",count:64)) })
        let refused:Bool=await withCheckedContinuation{ c in
            denied.authorize({c.resume(returning:$0)},onAccessLost:{})
        }
        precondition(!refused && denied.logicalPath(forOriginalName:"archive.img")==nil)
        do {
            _=try ProtectedArchiveCollection(manifestURL:manifest,appID:"other",opener:{_,_ in session})
            fatalError("Wrong application manifest accepted")
        } catch {}
        print("PASS: manifest authorized as a collection, explicit close and wrong installation/app are fail-closed")
        // Application lifecycle: the consumer sees only authorized paths.
        let gatedCollection = try ProtectedArchiveCollection(manifestURL:manifest,appID:"demo",
                    opener:{ file,_ in try await open(file,token:token) })
        let gate = ProtectedArchiveLaunchGate(collection:gatedCollection)
        var starts = 0, stops = 0
        let launched: Bool = await withCheckedContinuation { c in
            gate.start(requiredNames:["archive.img"], startConsumer:{ paths in
                starts += 1
                guard let path = paths["archive.img"] else { return false }
                return path.withCString{nativeConsumerTest($0)} == 0
            }, stopConsumer:{ stops += 1 }, onAccessLost:{}, completion:{ c.resume(returning:$0) })
        }
        precondition(launched && starts == 1 && stops == 0)
        let duplicate: Bool = await withCheckedContinuation { c in
            gate.start(requiredNames:["archive.img"],startConsumer:{ _ in starts += 1; return true },
                       stopConsumer:{ stops += 1 },onAccessLost:{},completion:{c.resume(returning:$0)})
        }
        precondition(!duplicate && starts == 1)
        gate.stop()
        gate.stop()
        precondition(stops == 1 && path.withCString{nativeDeniedTest($0)} == 0)
        let notFound: Bool = await withCheckedContinuation { c in
            gate.start(requiredNames:["missing.img"],startConsumer:{ _ in starts += 1; return true },
                       stopConsumer:{ stops += 1 },onAccessLost:{},completion:{c.resume(returning:$0)})
        }
        precondition(!notFound && starts == 1 && stops == 1)
        let canceled: Bool = await withCheckedContinuation { c in
            gate.start(requiredNames:["archive.img"],startConsumer:{ _ in starts += 1; return true },
                       stopConsumer:{ stops += 1 },onAccessLost:{},completion:{c.resume(returning:$0)})
            gate.stop()
        }
        precondition(!canceled && starts == 1 && stops == 1)
        let deniedGate=ProtectedArchiveLaunchGate(collection:denied)
        let noAccess: Bool = await withCheckedContinuation { c in
            deniedGate.start(requiredNames:["archive.img"],startConsumer:{ _ in starts += 1; return true },
                       stopConsumer:{ stops += 1 },onAccessLost:{},completion:{c.resume(returning:$0)})
        }
        precondition(!noAccess && starts == 1 && stops == 1)
        print("PASS: application launch gate refuses duplicate, missing, canceled, and unauthorized starts; teardown denies further reads")

    }
}
