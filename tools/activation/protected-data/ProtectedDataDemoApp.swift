import Foundation
import SwiftUI

// The demo uses a public fixture, NOT a production activation server or key.
private final class DemoAuthorization: @unchecked Sendable {
    static let shared = DemoAuthorization()
    private let lock = NSLock()
    private var granted = false
    func set(_ value: Bool) { lock.lock(); granted = value; lock.unlock() }
    func allowed() -> Bool { lock.lock(); defer { lock.unlock() }; return granted }
}
private final class DemoKeyProtocol: URLProtocol, @unchecked Sendable {
    override class func canInit(with request: URLRequest) -> Bool { request.url?.host == "example.invalid" }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        do {
            guard let url = request.url, url.path == "/data-key", request.httpMethod == "POST" else {
                throw URLError(.badURL)
            }
            var bytes = request.httpBody ?? Data()
            if bytes.isEmpty, let stream = request.httpBodyStream {
                stream.open(); defer { stream.close() }
                var buffer = [UInt8](repeating: 0, count: 4096)
                while stream.hasBytesAvailable {
                    let n = stream.read(&buffer,maxLength:4096)
                    if n <= 0 { break }
                    bytes.append(contentsOf:buffer.prefix(n))
                }
            }
            guard let body = try JSONSerialization.jsonObject(with: bytes) as? [String: Any],
                  body["game"] as? String == "demo",
                  let package = body["packageId"] as? String,
                  body["activationCode"] == nil else { throw URLError(.cannotParseResponse) }
            let allowed = DemoAuthorization.shared.allowed()
              && body["installationToken"] as? String == String(repeating:"a",count:64)
            let reply: [String:Any] = allowed ?
                ["allowed":true,"packageId":package,
                 "keyHex":(0..<32).map{String(format:"%02x",$0)}.joined(),
                 "expiresAt":Int64(Date().timeIntervalSince1970)+300] :
                ["error":"not_authorized"]
            let payload=try JSONSerialization.data(withJSONObject:reply)
            let header=HTTPURLResponse(url:url,statusCode:allowed ? 200:403,httpVersion:"HTTP/1.1",
                                       headerFields:["Cache-Control":"no-store"])!
            client?.urlProtocol(self,didReceive:header,cacheStoragePolicy:.notAllowed)
            client?.urlProtocol(self,didLoad:payload)
            client?.urlProtocolDidFinishLoading(self)
        } catch { client?.urlProtocol(self,didFailWithError:error) }
    }
}
@MainActor
private final class DemoModel: ObservableObject {
    @Published var code = ""
    @Published var status = "Locked"
    @Published var result = "—"
    @Published var busy = false
    @Published var unlocked = false
    private var handle: UInt64 = 0

    func tryRead(activate: Bool) {
        guard !busy else { return }
        if activate && code != "DEMO-2026" {
            status = "Wrong demo code"; result = "Data remains locked"; return
        }
        busy=true
        if activate { DemoAuthorization.shared.set(true) }
        status = "Checking access"
        Task {
            defer { busy=false }
            do {
                guard let file=Bundle.main.url(forResource:"example",withExtension:"nxdata") else {
                    status="Missing fixture";return
                }
                let config=URLSessionConfiguration.ephemeral
                config.protocolClasses=[DemoKeyProtocol.self]
                let session=try await ProtectedDataSession.open(file:file,
                    endpoint:URL(string:"https://example.invalid")!,game:"demo",
                    installationToken:String(repeating:"a",count:64),configuration:config)
                if handle != 0 { nxpd_close(handle) }
                handle=ProtectedDataNativeBridge.retain(session)
                guard handle != 0 else { status="No session handle";return }
                var size:UInt64=0
                guard nxpd_size(handle,&size)==0, size>=4350 else { status="Size check failed";return }
                var out=[UInt8](repeating:0,count:256)
                let n=out.withUnsafeMutableBytes {
                    nxpd_read(handle,4090,$0.baseAddress,256)
                }
                guard n==256 else { status="Read failed";return }
                unlocked=true; status="UNLOCKED · PASS"
                result="\(size) encrypted bytes read through authenticated native session. Cross-chunk read: 256 bytes."
            } catch ProtectedDataSession.Failure.forbidden {
                unlocked=false; status="LOCKED · PASS"; result="Access denied without a valid demo activation."
            } catch {
                unlocked=false; status="FAIL"; result=error.localizedDescription
            }
        }
    }

    func revoke() {
        guard !busy else { return }
        DemoAuthorization.shared.set(false)
        if handle != 0 { nxpd_close(handle); handle=0 }
        unlocked=false; code=""; status="Revoked / locked"
        result="New key requests are denied."
        tryRead(activate:false)
    }
}
@main
struct ProtectedDataDemoApp: App {
    @StateObject private var model=DemoModel()
    var body: some Scene {
        WindowGroup {
            NavigationStack {
                ScrollView {
                    VStack(alignment:.leading,spacing:16) {
                        Text("Protected Data").font(.largeTitle.bold())
                        Text("Original sample · local demonstration only").foregroundStyle(.secondary)
                        Text(model.status).font(.title2.bold())
                            .foregroundStyle(model.unlocked ? Color.green : Color.primary)
                        Text(model.result).font(.body)
                            .frame(maxWidth:.infinity,alignment:.leading)
                            .padding().background(.thinMaterial,in:RoundedRectangle(cornerRadius:12))
                        Text("Demo activation code: DEMO-2026").font(.subheadline)
                        SecureField("Activation code",text:$model.code)
                            .textFieldStyle(.roundedBorder)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled(true)
                        Button("Activate & read data") { model.tryRead(activate:true) }
                            .buttonStyle(.borderedProminent).disabled(model.busy)
                        Button("Try reading without another code") { model.tryRead(activate:false) }
                            .buttonStyle(.bordered).disabled(model.busy)
                        Button("Revoke demo access") { model.revoke() }
                            .buttonStyle(.bordered).disabled(model.busy)
                        Text("This app uses a public test fixture and a mock authorization service. It contains no game assets or production secrets and does not connect to the live server.")
                            .font(.footnote).foregroundStyle(.secondary)
                    }.padding(20)
                }.navigationTitle("Data Access")
            }
        }
    }
}
