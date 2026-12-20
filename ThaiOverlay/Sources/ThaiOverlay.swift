import UIKit
import ReplayKit
import Translation
import Vision
import ImageIO
import CoreMedia

// Called only once the normal launcher and activation have completed.
@_cdecl("connections_thai_install")
public func connectionsThaiInstall(_ opaque: UnsafeMutableRawPointer) {
    let parent = Unmanaged<UIViewController>.fromOpaque(opaque).takeUnretainedValue()
    DispatchQueue.main.async {
        if #available(iOS 26.0, *) { ThaiPanel.shared.attach(parent) }
    }
}

private enum THMode { case menu, story }
private struct THLine {
    let text: String
    let box: CGRect
}

// No capture buffer or pixel data escapes ReplayKit's callback.
private final class THReader: @unchecked Sendable {
    private let lock = NSLock()
    private var next = 0.0
    private var busy = false
    private var stopped = false
    private var mode = THMode.menu
    private var ticket = 0
    func select(_ m: THMode, _ t: Int) {
        lock.lock(); defer { lock.unlock() }
        mode = m; ticket = t; next = 0
    }
    func stop() { lock.lock(); stopped = true; lock.unlock() }
    func process(_ sample: CMSampleBuffer, done: (Int, THMode, [THLine]) -> Void) {
        let now = ProcessInfo.processInfo.systemUptime
        lock.lock()
        guard !stopped, !busy, now >= next else { lock.unlock(); return }
        let m = mode, t = ticket
        busy = true
        let gap = m == .story ? 0.66 : 1.35
        next = now + gap
        lock.unlock()
        defer {
            let end = ProcessInfo.processInfo.systemUptime
            lock.lock()
            if t == ticket { next = max(next, end + min(3.0, (end-now)*3)) }
            busy = false
            lock.unlock()
        }
        guard !Thread.isMainThread, let image = CMSampleBufferGetImageBuffer(sample) else { return }
        var orientation = CGImagePropertyOrientation.up
        if let n = CMGetAttachment(sample, key: RPVideoSampleOrientationKey as CFString,
                                   attachmentModeOut: nil) as? NSNumber {
            orientation = CGImagePropertyOrientation(rawValue:n.uint32Value) ?? .up
        }
        let req = VNRecognizeTextRequest()
        req.recognitionLevel = .fast
        req.recognitionLanguages = ["en-US"]
        req.usesLanguageCorrection = false
        req.preferBackgroundProcessing = true
        req.minimumTextHeight = 0.016
        // Top banner is outside the OCR region, so it never translates its own output.
        req.regionOfInterest = m == .story ?
            CGRect(x:0.115,y:0.035,width:0.77,height:0.34) :
            CGRect(x:0.10,y:0.055,width:0.58,height:0.81)
        do {
            try VNImageRequestHandler(cvPixelBuffer:image, orientation:orientation, options:[:]).perform([req])
            let lines = (req.results ?? []).compactMap { obs -> THLine? in
                guard let hit = obs.topCandidates(1).first, hit.confidence >= 0.38 else { return nil }
                let word = hit.string.trimmingCharacters(in:.whitespacesAndNewlines)
                guard (3...170).contains(word.count), word.range(of:"[a-zA-Z]{2}",options:.regularExpression) != nil,
                      word.range(of:"(?i)^[0-9. ]*fps$",options:.regularExpression) == nil else { return nil }
                return THLine(text:word,box:obs.boundingBox)
            }.sorted { $0.box.midY > $1.box.midY }
            done(t,m,lines)
        } catch { done(t,m,[]) }
    }
}

@available(iOS 26.0, *)
@MainActor private final class ThaiPanel: NSObject {
    static let shared = ThaiPanel()
    private weak var parent: UIViewController?
    private let button = UIButton(type:.system)
    private let banner = UILabel()
    private let menuBox = UIView()
    private var tags = [UILabel]()
    private let recorder = RPScreenRecorder.shared()
    private var reader: THReader?
    private var ticket = 0
    private var active = false
    private var switching = false
    private var story = false
    private var translating = false
    private var latest = ""
    private var displayed = ""
    private var job: Task<Void,Never>?
    private var expiry: Timer?
    private var session: TranslationSession?
    private var cache = [String:String]()
    private var words = [String:String]()
    private func key(_ s:String) -> String {
        s.lowercased().replacingOccurrences(of:"[^a-z0-9]+",with:" ",options:.regularExpression)
          .trimmingCharacters(in:.whitespaces)
    }
    // Accept stray controller icons or OCR fragments around a full known menu label.
    private func menuKey(_ text:String) -> String {
        let k = key(text)
        if words[k] != nil { return k }
        let padded = " " + k + " "
        if let match = menuKeys.first(where:{ padded.contains(" " + $0 + " ") }) { return match }
        return k
    }
    private var menuKeys = [String]()
    func attach(_ vc:UIViewController) {
        guard parent == nil else { return }
        parent = vc
        for (k,v) in THLexicon.words { words[key(k)] = v }
        if let url = FileManager.default.urls(for:.documentDirectory,in:.userDomainMask).first?.appendingPathComponent("ThaiOverlay.json"),
           let data = try? Data(contentsOf:url),data.count < 1048576,
           let edits = try? JSONDecoder().decode([String:String].self,from:data) {
            for (k,v) in edits where !v.isEmpty { words[key(k)] = v }
        }
        menuKeys = words.keys.filter { $0.count >= 7 }.sorted { $0.count > $1.count }
        let v = vc.view!
        menuBox.frame = v.bounds
        menuBox.autoresizingMask = [.flexibleWidth,.flexibleHeight]
        menuBox.isUserInteractionEnabled = false
        v.addSubview(menuBox)
        for _ in 0..<9 {
            let l = UILabel()
            l.textColor = .white; l.backgroundColor = UIColor.black.withAlphaComponent(0.88)
            l.textAlignment = .center; l.layer.cornerRadius = 5; l.clipsToBounds = true
            l.font = .systemFont(ofSize:15,weight:.semibold)
            l.adjustsFontSizeToFitWidth = true; l.minimumScaleFactor = 0.65
            l.isHidden = true; menuBox.addSubview(l); tags.append(l)
        }
        banner.font = .systemFont(ofSize:18,weight:.bold)
        banner.numberOfLines = 2; banner.adjustsFontSizeToFitWidth = true; banner.minimumScaleFactor = 0.68
        banner.textColor = .white; banner.textAlignment = .center
        banner.backgroundColor = UIColor.black.withAlphaComponent(0.86)
        banner.layer.cornerRadius = 9; banner.clipsToBounds = true; banner.isHidden = true
        button.backgroundColor = UIColor.black.withAlphaComponent(0.8)
        button.layer.cornerRadius = 12; button.tintColor = .systemYellow
        button.setTitle("TH",for:.normal)
        button.addTarget(self,action:#selector(tap),for:.touchUpInside)
        for item in [banner,button] as [UIView] { item.translatesAutoresizingMaskIntoConstraints = false; v.addSubview(item) }
        let safe = v.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            button.leadingAnchor.constraint(equalTo:safe.leadingAnchor,constant:4),
            button.centerYAnchor.constraint(equalTo:safe.centerYAnchor),
            button.widthAnchor.constraint(equalToConstant:46),button.heightAnchor.constraint(equalToConstant:42),
            banner.centerXAnchor.constraint(equalTo:v.centerXAnchor),
            banner.topAnchor.constraint(equalTo:safe.topAnchor,constant:2),
            banner.widthAnchor.constraint(equalTo:v.widthAnchor,multiplier:0.68),
            banner.heightAnchor.constraint(equalTo:v.heightAnchor,multiplier:0.125)
        ])
        NotificationCenter.default.addObserver(self,selector:#selector(pauseOverlay),name:UIApplication.didEnterBackgroundNotification,object:nil)
        NotificationCenter.default.addObserver(self,selector:#selector(heat),name:ProcessInfo.thermalStateDidChangeNotification,object:nil)
    }
    @objc private func heat() {
        if ProcessInfo.processInfo.thermalState.rawValue >= ProcessInfo.ThermalState.serious.rawValue {
            pauseOverlay()
        }
    }
    @objc private func pauseOverlay() { if active { stop() } }
    private func clear() {
        expiry?.invalidate()
        displayed = ""
        banner.isHidden = true
        for tag in tags { tag.isHidden = true }
    }
    private func note(_ text:String) {
        clear(); banner.text = text; banner.isHidden = false
        expire(4)
    }
    private func expire(_ seconds:Double) {
        expiry?.invalidate()
        expiry = Timer.scheduledTimer(withTimeInterval:seconds,repeats:false) { [weak self] _ in
            Task { @MainActor in self?.clear() }
        }
    }
    @objc private func tap() {
        guard !switching else { return }
        if active && story { stop(); return }
        if active {
            story = true; ticket += 1; clear(); latest = ""
            job?.cancel(); translating = false
            reader?.select(.story,ticket); button.setTitle("ซับ",for:.normal)
            note("ซับไทย • แตะซับเพื่อปิด"); return
        }
        guard recorder.isAvailable, !recorder.isRecording else { note("หยุดการอัดหน้าจอหรือการแชร์จอก่อน"); return }
        guard ProcessInfo.processInfo.thermalState.rawValue < ProcessInfo.ThermalState.serious.rawValue else { note("เครื่องร้อน พักการแปลก่อน"); return }
        switching = true; ticket += 1
        let worker = THReader()
        reader = worker; worker.select(.menu,ticket)
        button.setTitle("…",for:.normal)
        recorder.isMicrophoneEnabled = false
        recorder.startCapture(handler:{ [weak self] buffer,kind,error in
            if error != nil {
                Task { @MainActor in
                    if let self, self.reader === worker, self.active { self.stop(); self.note("การอ่านหน้าจอหยุดแล้ว") }
                }
                return
            }
            guard kind == .video else { return }
            worker.process(buffer) { generation,mode,lines in
                Task { @MainActor in self?.render(generation,mode,lines) }
            }
        },completionHandler:{ [weak self] error in
            Task { @MainActor in
                guard let self else { return }
                self.switching = false
                if error != nil {
                    worker.stop(); self.reader = nil; self.button.setTitle("TH",for:.normal)
                    self.note("เปิดการจับภาพไม่ได้ • ตรวจสิทธิ์ ReplayKit"); return
                }
                self.active = true
                if UIApplication.shared.applicationState == .background { self.stop(); return }
                self.button.setTitle("เมนู",for:.normal)
                self.note("แตะเมนูเพื่อเปลี่ยนเป็นซับ • แตะซับเพื่อปิด")
            }
        })
    }
    private func stop() {
        guard active else { return }
        active = false; story = false; ticket += 1; switching = true
        reader?.stop(); reader = nil; job?.cancel(); job = nil; translating = false
        clear(); latest = ""; session = nil; cache.removeAll()
        button.setTitle("TH",for:.normal)
        recorder.stopCapture { [weak self] _ in Task { @MainActor in self?.switching = false } }
    }
    private func translate(_ input:String, anime:Bool) async throws -> String {
        let id = anime ? key(input) : menuKey(input)
        if let known = words[id] { return known }
        let cacheKey = (anime ? "s" : "m") + input
        if let saved = cache[cacheKey] { return saved }
        if session == nil {
            session = TranslationSession(installedSource: Locale.Language(identifier:"en"),target:Locale.Language(identifier:"th"))
        }
        guard let engine = session else { throw CancellationError() }
        var result = try await engine.translate(input).targetText
        try Task.checkCancellation()
        if anime {
            for (a,b) in THLexicon.style { result = result.replacingOccurrences(of:a,with:b) }
        }
        if cache.count >= 512 { cache.removeAll(keepingCapacity:true) }
        cache[cacheKey] = result
        return result
    }
    private func render(_ t:Int,_ mode:THMode,_ readings:[THLine]) {
        guard active, t == ticket, UIApplication.shared.applicationState == .active else { return }
        let anime = mode == .story
        let texts:[String]
        if anime {
            let candidates = readings.filter {
                $0.box.width > 0.07 && abs($0.box.midX-0.5) < 0.32 &&
                  !["confirm","next","skip","return","options","back"].contains(key($0.text))
            }.prefix(3)
            let line = candidates.map { $0.text }.joined(separator:" ")
            texts = line.isEmpty ? [] : [line]
        } else {
            var seen = Set<String>()
            texts = Array(readings.map { $0.text }.filter {
                let k = menuKey($0)
                return !k.isEmpty && seen.insert(k).inserted && ($0.count < 52 || words[k] != nil)
            }.prefix(tags.count))
        }
        latest = texts.joined(separator:"\n")
        guard !texts.isEmpty else { return }
        if latest == displayed { expire(anime ? 1.65 : 3.5); return }
        guard !translating else { return }
        let expected = latest
        translating = true
        job = Task { [weak self] in
            guard let self else { return }
            defer { if t == self.ticket { self.translating = false } }
            var output = [String]()
            var unavailable = false
            for text in texts {
                guard !Task.isCancelled, t == self.ticket else { return }
                if unavailable && self.words[anime ? self.key(text) : self.menuKey(text)] == nil { continue }
                do {
                    let value = try await self.translate(text,anime:anime)
                    output.append(value)
                } catch { unavailable = true }
            }
            guard !Task.isCancelled, self.active, t == self.ticket, self.latest == expected else { return }
            if output.isEmpty {
                if unavailable { self.note("ดาวน์โหลดภาษาอังกฤษและไทยในแอปแปลภาษาของ Apple ก่อน") }
                return
            }
            self.clear()
            self.displayed = expected
            if anime {
                self.banner.text = output[0]; self.banner.isHidden = false
            } else {
                let b = self.menuBox.bounds
                let height = min(31,b.height*0.73/CGFloat(output.count))
                for (i,text) in output.enumerated() {
                    let tag = self.tags[i]
                    tag.frame = CGRect(x:b.width*0.69,y:b.height*0.145+CGFloat(i)*height,width:b.width*0.235,height:height-1)
                    tag.text = text; tag.isHidden = false
                }
            }
            self.expire(anime ? 1.65 : 3.5)
        }
    }
}
