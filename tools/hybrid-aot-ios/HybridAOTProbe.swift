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
    @Published var busy = false

    func run() {
        guard !busy else { return }
        busy = true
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
            status = result.ok ? "PASS" : "FAIL"
            busy = false
        }
    }

    private static func measure() -> (ok: Bool, matched: String, flags: String, floating: String, aot: String, reference: String, checksum: String) {
        var state: UInt32 = 42
        let cases = 10_000
        var integerMatches = 0
        var flagMatches = 0
        var floatMatches = 0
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
        }
        let loops = 200_000
        var aotSum: UInt64 = 0
        var referenceSum: UInt64 = 0
        let start = DispatchTime.now().uptimeNanoseconds
        for i in 0..<loops { aotSum = aotSum &+ UInt64(aot_v2_eval(UInt32(i))) }
        let middle = DispatchTime.now().uptimeNanoseconds
        for i in 0..<loops { referenceSum = referenceSum &+ UInt64(reference_v2_eval(UInt32(i))) }
        let end = DispatchTime.now().uptimeNanoseconds
        return (integerMatches == cases && flagMatches == cases * 2 && floatMatches == cases && aotSum == referenceSum,
                "\(integerMatches)/\(cases)", "\(flagMatches)/\(cases * 2)", "\(floatMatches)/\(cases)",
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
                        Text("Hybrid AOT V2")
                            .font(.largeTitle.bold())
                        Text("Native ARM64 • synthetic control flow and arithmetic")
                            .foregroundStyle(.secondary)
                        metric("Result", model.status)
                        metric("Integer / bounded memory", model.matched)
                        metric("ADD / SUB flags", model.flags)
                        metric("Floating point", model.floating)
                        metric("V2 AOT · 200,000 calls", model.aotTime)
                        metric("Reference C · 200,000 calls", model.referenceTime)
                        metric("Checksum", model.checksum)
                        Text("This benchmark measures a small original program, not x86 game speed. Both timed paths run natively on ARM64.")
                            .font(.footnote).foregroundStyle(.secondary)
                        Button {
                            model.run()
                        } label: {
                            Label(model.busy ? "Testing…" : "Run ARM64 test", systemImage: "play.fill")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                    }
                    .padding(20)
                }
                .navigationTitle("AOT Probe")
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
