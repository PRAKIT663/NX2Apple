import SwiftUI
import Foundation

@MainActor
final class AOTProbeModel: ObservableObject {
    @Published var status = "Ready"
    @Published var matched = "—"
    @Published var flags = "—"
    @Published var floating = "—"
    @Published var aotTime = "—"
    @Published var referenceTime = "—"
    @Published var checksum = "—"
    @Published var simd = "—"
    @Published var memory = "—"
    @Published var gpu = "—"
    @Published var gpuTime = "—"
    @Published var mixedCPU = "—"
    @Published var ram = "—"
    @Published var sceneStatus = "—"
    @Published var low = "—"
    @Published var high = "—"
    @Published var thermal = "—"
    @Published var sceneMemory = "—"
    @Published var quick = "—"
    @Published var currentThermal = SceneProbe.thermalName(ProcessInfo.processInfo.thermalState)
    @Published var busy = false
    @Published var v5Status = "Ready"
    @Published var v5Matches = "—"
    @Published var v5Digest = "—"
    @Published var v5AOTTime = "—"
    @Published var v5ReferenceTime = "—"

    func runV5() {
        guard !busy else { return }
        refreshThermal()
        v5Matches = "—"
        v5Digest = "—"
        v5AOTTime = "—"
        v5ReferenceTime = "—"
        guard !SceneProbe.tooHot() else {
            v5Status = "Deferred (thermal limit)"
            return
        }
        busy = true
        v5Status = "Validating original x86 fixture"
        Task {
            await Task.yield()
            guard !SceneProbe.tooHot() else {
                v5Status = "Deferred (thermal limit)"
                busy = false
                return
            }
            var digest: UInt64 = 0
            let count = v5_validate(&digest)
            v5Matches = "\(count)/10049"
            v5Digest = String(format: "%016llx", digest)
            let valid = count == 10049 && digest == 0x36b5a91180562492
            v5Status = valid ? "PASS" : "FAIL"
            if valid && !SceneProbe.tooHot() {
                let loops = 200_000
                var armSum: UInt64 = 0
                var refSum: UInt64 = 0
                let begin = DispatchTime.now().uptimeNanoseconds
                for i in 0..<loops {
                    armSum &+= UInt64(aot_v5_fixture(UInt32(i), UInt32(i) &* 22695477 &+ 1))
                }
                let middle = DispatchTime.now().uptimeNanoseconds
                for i in 0..<loops {
                    refSum &+= UInt64(reference_v5_fixture(UInt32(i), UInt32(i) &* 22695477 &+ 1))
                }
                let end = DispatchTime.now().uptimeNanoseconds
                v5AOTTime = String(format: "%.3f ms", Double(middle - begin) / 1_000_000)
                v5ReferenceTime = String(format: "%.3f ms", Double(end - middle) / 1_000_000)
                if armSum != refSum { v5Status = "FAIL" }
            }
            refreshThermal()
            busy = false
        }
    }

    func refreshThermal() {
        currentThermal = SceneProbe.thermalName(ProcessInfo.processInfo.thermalState)
    }

    private func runScene(quickOnly: Bool) async {
        status = quickOnly ? "Testing one lightweight frame" : "Testing textured scenes"
        let scene = await Task.detached(priority: .userInitiated) {
            SceneProbe.run(quickOnly: quickOnly)
        }.value
        quick = scene.quick
        sceneStatus = scene.status
        low = scene.low
        high = scene.high
        thermal = scene.thermal
        sceneMemory = scene.memory
        status = scene.passed ? "PASS" : (scene.partial ? "INCOMPLETE" : "FAIL")
        refreshThermal()
    }

    func run() {
        guard !busy else { return }
        refreshThermal()
        busy = true
        matched = "—"; flags = "—"; floating = "—"; aotTime = "—"; referenceTime = "—"
        checksum = "—"; simd = "—"; memory = "—"; gpu = "—"; gpuTime = "—"; mixedCPU = "—"; ram = "—"
        quick = "—"; sceneStatus = "—"; low = "—"; high = "—"; thermal = "—"; sceneMemory = "—"
        if SceneProbe.tooHot() {
            Task {
                await runScene(quickOnly: true)
                busy = false
            }
            return
        }
        status = "Testing native ARM64"
        Task {
            await Task.yield()
            let result = Self.measure()
            matched = result.matched
            flags = result.flags
            floating = result.floating
            aotTime = result.aot
            referenceTime = result.reference
            checksum = result.checksum
            simd = result.simd
            memory = result.memory
            if SceneProbe.tooHot() {
                if result.ok { await runScene(quickOnly: true) }
                else { status = "FAIL" }
                busy = false
                return
            }
            status = "Testing Metal"
            await Task.yield()
            let metal = await Task.detached(priority: .userInitiated) {
                MetalProbe.run()
            }.value
            gpu = metal.status
            gpuTime = metal.timing
            mixedCPU = metal.cpu
            ram = metal.memory
            if result.ok && metal.passed {
                await runScene(quickOnly: SceneProbe.tooHot())
            } else {
                status = "FAIL"
                sceneStatus = "Skipped (V3 prerequisite failed)"
                low = "—"
                high = "—"
                thermal = "—"
                sceneMemory = "—"
            }
            busy = false
        }
    }

    private static func measure() -> (ok: Bool, matched: String, flags: String, floating: String, simd: String, memory: String, aot: String, reference: String, checksum: String) {
        var state: UInt32 = 42
        let cases = 10_000
        var integerMatches = 0
        var flagMatches = 0
        var floatMatches = 0
        var simdMatches = 0
        var memoryMatches = 0
        for _ in 0..<cases {
            state = state &* 1664525 &+ 1013904223
            let other = state &* 22695477 &+ 1
            if aot_eval(state) == reference_eval(state) && aot_v2_eval(state) == reference_v2_eval(state) {
                integerMatches += 1
            }
            if aot_flags_add(state, other) == reference_flags_add(state, other) { flagMatches += 1 }
            if aot_flags_sub(state, other) == reference_flags_sub(state, other) { flagMatches += 1 }
            let x = Double(state & 0xffff) / 8 - 4096
            let y = Double(other & 0x7ff) / 16 - 64
            if aot_v2_float(x, y) == reference_v2_float(x, y) { floatMatches += 1 }
            if v3_check_simd(state) == 1 { simdMatches += 1 }
            if v3_check_memory(other) == 1 { memoryMatches += 1 }
        }
        let loops = 200_000
        var aotSum: UInt64 = 0
        var referenceSum: UInt64 = 0
        let start = DispatchTime.now().uptimeNanoseconds
        for i in 0..<loops { aotSum = aotSum &+ UInt64(aot_v2_eval(UInt32(i))) }
        let middle = DispatchTime.now().uptimeNanoseconds
        for i in 0..<loops { referenceSum = referenceSum &+ UInt64(reference_v2_eval(UInt32(i))) }
        let end = DispatchTime.now().uptimeNanoseconds
        return (integerMatches == cases && flagMatches == cases * 2 && floatMatches == cases && simdMatches == cases && memoryMatches == cases && aotSum == referenceSum,
                "\(integerMatches)/\(cases)", "\(flagMatches)/\(cases * 2)", "\(floatMatches)/\(cases)", "\(simdMatches)/\(cases)", "\(memoryMatches)/\(cases)",
                String(format: "%.3f ms", Double(middle - start) / 1_000_000),
                String(format: "%.3f ms", Double(end - middle) / 1_000_000),
                String(aotSum, radix: 16))
    }
}

@main
struct HybridAOTProbeApp: App {
    @StateObject private var model = AOTProbeModel()
    var body: some Scene {
        WindowGroup {
            NavigationStack {
                ScrollView {
                    VStack(alignment: .leading, spacing: 15) {
                        Text("Hybrid AOT V5")
                            .font(.largeTitle.bold())
                        Text("Native ARM64 • original fixed x86-64 instruction fixture • native ARM64")
                            .foregroundStyle(.secondary)
                        metric("V5 x86 fixture result", model.v5Status)
                        metric("Native x86 / ARM64 reference cases", model.v5Matches)
                        metric("Digest (native x86: 36b5a91180562492)", model.v5Digest)
                        metric("Translated ARM64 · 200,000 calls", model.v5AOTTime)
                        metric("Reference C · 200,000 calls", model.v5ReferenceTime)
                        Button {
                            model.runV5()
                        } label: {
                            Label(model.busy ? "Testing…" : "Run x86 → ARM64 test", systemImage: "play.fill")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                        Text("A fixed 42-byte original x86-64 function was assembled and tested on x86. The translated ARM64 result must match the native x86 digest and the C oracle. This is not a general executable translator.")
                            .font(.footnote).foregroundStyle(.secondary)
                        Divider()
                        Text("Previous V4.1 tests").font(.title2.bold())
                        metric("V4.1 result", model.status)
                        metric("Live thermal state", model.currentThermal)
                        metric("Quick texture / mipmap / depth / alpha", model.quick)
                        metric("Integer / bounded memory", model.matched)
                        metric("ADD / SUB flags", model.flags)
                        metric("Floating point", model.floating)
                        metric("V2 AOT · 200,000 calls", model.aotTime)
                        metric("Reference C · 200,000 calls", model.referenceTime)
                        metric("Checksum", model.checksum)
                        metric("NEON SIMD (integer + float)", model.simd)
                        metric("Guarded memory", model.memory)
                        metric("Metal compute + 3D", model.gpu)
                        metric("GPU command time", model.gpuTime)
                        metric("CPU after GPU submission", model.mixedCPU)
                        metric("Allocated buffers / RAM", model.ram)
                        metric("Texture / mipmap / depth / alpha", model.sceneStatus)
                        metric("640 × 360 scene", model.low)
                        metric("1280 × 720 scene", model.high)
                        metric("Thermal state", model.thermal)
                        metric("Scene memory", model.sceneMemory)
                        Text("This benchmark measures a small original program, not x86 game speed. Both CPU paths run natively on ARM64. Metal measures short synthetic offscreen workloads, not displayed or game FPS. At Serious, only one 64 × 64 correctness frame is allowed. At Critical, new GPU work is skipped. Full profiles stop for Serious/Critical or an eight-second profile limit. Device RAM is total physical memory, not available app memory.")
                            .font(.footnote).foregroundStyle(.secondary)
                        Button {
                            model.run()
                        } label: {
                            Label(model.busy ? "Testing…" : "Run V4.1 graphics test", systemImage: "play.fill")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                    }
                    .padding(20)
                }
                .navigationTitle("AOT Probe")
                .onReceive(NotificationCenter.default.publisher(for: ProcessInfo.thermalStateDidChangeNotification)) { _ in
                    model.refreshThermal()
                }
            }
        }
    }
    private func metric(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.headline.monospacedDigit()).textSelection(.enabled)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 14))
    }
}
