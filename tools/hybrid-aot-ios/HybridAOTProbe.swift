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
    @Published var v7Status = "Ready"
    @Published var v7Integer = "—"
    @Published var v7FP = "—"
    @Published var v7Guard = "—"
    @Published var v7Digest = "—"
    @Published var v7Time = "—"

    func runV7() {
        guard !busy else { return }
        refreshThermal()
        v7Integer = "—"; v7FP = "—"; v7Guard = "—"; v7Digest = "—"; v7Time = "—"
        guard !SceneProbe.tooHot() else {
            v7Status = "Deferred (thermal limit)"
            return
        }
        busy = true
        v7Status = "Checking the original x86-32 SSE2 fixture"
        Task {
            await Task.yield()
            guard !SceneProbe.tooHot() else {
                v7Status = "Deferred (thermal limit)"
                busy = false
                return
            }
            var integer: UInt32 = 0, fp: UInt32 = 0, guardCount: UInt32 = 0, digest: UInt32 = 0
            let start = DispatchTime.now().uptimeNanoseconds
            v7_validate(&integer, &fp, &guardCount, &digest)
            let elapsed = Double(DispatchTime.now().uptimeNanoseconds - start) / 1_000_000
            v7Integer = "\(integer)/10049"
            v7FP = "\(fp)/10049"
            v7Guard = "\(guardCount)/10049"
            v7Digest = String(format: "%08x", digest)
            v7Time = String(format: "%.3f ms (validation + checks)", elapsed)
            v7Status = integer == 10049 && fp == 10049 && guardCount == 10049
                && digest == 0x03b898b6 ? "PASS" : "FAIL"
            refreshThermal()
            busy = false
        }
    }

    @Published var v6Status = "Ready"
    @Published var v6Optimized = "—"
    @Published var v6Stack = "—"
    @Published var v6Baseline = "—"
    @Published var v6Fast = "—"
    @Published var v6Reference = "—"
    @Published var v6Speedup = "—"

    func runV6() {
        guard !busy else { return }
        refreshThermal()
        v6Optimized = "—"; v6Stack = "—"; v6Baseline = "—"
        v6Fast = "—"; v6Reference = "—"; v6Speedup = "—"
        guard !SceneProbe.tooHot() else {
            v6Status = "Deferred (thermal limit)"
            return
        }
        busy = true
        v6Status = "Checking optimized and stack fixtures"
        Task {
            await Task.yield()
            guard !SceneProbe.tooHot() else {
                v6Status = "Deferred (thermal limit)"
                busy = false
                return
            }
            var opt: UInt32 = 0, stack: UInt32 = 0
            var optDigest: UInt64 = 0, stackDigest: UInt64 = 0
            v6_validate(&opt, &stack, &optDigest, &stackDigest)
            v6Optimized = "\(opt)/10049 · " + String(format: "%016llx", optDigest)
            v6Stack = "\(stack)/10049 · " + String(format: "%016llx", stackDigest)
            let valid = opt == 10049 && stack == 10049
                && optDigest == 0x36b5a91180562492 && stackDigest == 0x824baa8dea35e1fc
            v6Status = valid ? "PASS" : "FAIL"
            if valid {
                var times = [[Double](), [Double](), [Double]()]
                var checksum: UInt64?
                var equal = true
                // Rotate order to reduce systematic warm-up / frequency bias.
                for round in 0..<5 {
                    for offset in 0..<3 {
                        if SceneProbe.tooHot() { break }
                        let path = (round + offset) % 3
                        let sample = Self.v6Time(path)
                        times[path].append(sample.0)
                        if let prior = checksum { equal = equal && prior == sample.1 }
                        else { checksum = sample.1 }
                    }
                    if SceneProbe.tooHot() { break }
                }
                if !equal { v6Status = "FAIL (timing checksum)" }
                if times.allSatisfy({ $0.count == 5 }) {
                    let medians = times.map { $0.sorted()[2] }
                    v6Baseline = String(format: "%.3f ms", medians[0])
                    v6Fast = String(format: "%.3f ms", medians[1])
                    v6Reference = String(format: "%.3f ms", medians[2])
                    v6Speedup = medians[1] > 0 ? String(format: "%.2f× V5/optimized", medians[0]/medians[1]) : "—"
                } else {
                    v6Speedup = "Timing deferred (thermal limit)"
                }
            }
            refreshThermal()
            busy = false
        }
    }

    private static func v6Time(_ path: Int) -> (Double, UInt64) {
        var sum: UInt64 = 0
        let start = DispatchTime.now().uptimeNanoseconds
        switch path {
        case 0:
            for i in 0..<200_000 { sum &+= UInt64(aot_v5_fixture(UInt32(i), UInt32(i) &* 22695477 &+ 1)) }
        case 1:
            for i in 0..<200_000 { sum &+= UInt64(aot_v6_optimized(UInt32(i), UInt32(i) &* 22695477 &+ 1)) }
        default:
            for i in 0..<200_000 { sum &+= UInt64(reference_v5_fixture(UInt32(i), UInt32(i) &* 22695477 &+ 1)) }
        }
        return (Double(DispatchTime.now().uptimeNanoseconds - start) / 1_000_000, sum)
    }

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
    @State private var showInteractiveScene = false
    var body: some Scene {
        WindowGroup {
            NavigationStack {
                ScrollView {
                    VStack(alignment: .leading, spacing: 15) {
                        Text("Hybrid AOT V8")
                            .font(.largeTitle.bold())
                        Text("Original interactive 3D • native ARM64 and Metal")
                            .foregroundStyle(.secondary)
                        Button {
                            showInteractiveScene = true
                        } label: {
                            Label("Open V8 interactive 3D", systemImage: "cube.transparent")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                        Text("Load the bundled original mesh, rotate and zoom it in Metal, and check CPU/GPU timing. No game files required.")
                            .font(.footnote).foregroundStyle(.secondary)
                        Divider()
                        Text("Previous V7 test").font(.title2.bold())
                        metric("V7 result", model.v7Status)
                        metric("SSE2 integer / shuffle", model.v7Integer)
                        metric("SSE2 FP64 bit-exact", model.v7FP)
                        metric("Fixed buffer guards / read-only inputs", model.v7Guard)
                        metric("Digest (x86-32 emulation: 03b898b6)", model.v7Digest)
                        metric("Validation time", model.v7Time)
                        Button {
                            model.runV7()
                        } label: {
                            Label(model.busy ? "Testing…" : "Run V7 SSE2 test", systemImage: "play.fill")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                        Text("Original 61-byte x86-32 cdecl fixture, assembled and checked in 32-bit emulation. Native ARM64 runs precompiled NEON instructions. No executable loader or general SSE2 support.")
                            .font(.footnote).foregroundStyle(.secondary)
                        Divider()
                        Text("Previous V6 test").font(.title2.bold())
                        metric("V6 result", model.v6Status)
                        metric("Optimized arithmetic", model.v6Optimized)
                        metric("Stack / call / bounded memory", model.v6Stack)
                        metric("V5 baseline · median 200,000 calls", model.v6Baseline)
                        metric("V6 optimized · median 200,000 calls", model.v6Fast)
                        metric("Reference C · median 200,000 calls", model.v6Reference)
                        metric("V6 speed ratio", model.v6Speedup)
                        Button {
                            model.runV6()
                        } label: {
                            Label(model.busy ? "Testing…" : "Run V6 test", systemImage: "play.fill")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                        Text("Fixed original x86 fixtures only. Timing compares five rounds per path, not game speed. Stack accesses are confined to three local words.")
                            .font(.footnote).foregroundStyle(.secondary)
                        Divider()
                        Text("Previous V5 test").font(.title2.bold())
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
                .sheet(isPresented: $showInteractiveScene) { InteractiveSceneView() }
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
