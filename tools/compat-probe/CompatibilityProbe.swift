import Foundation
import SwiftUI
import Metal
import os

@MainActor
final class ProbeModel: ObservableObject {
    @Published var status = "Ready"
    @Published var gpuTime = "—"
    @Published var details: [String] = []
    @Published var busy = false
    private let device = MTLCreateSystemDefaultDevice()

    var gpuName: String { device?.name ?? "Unavailable" }
    var bcSupport: String {
        guard let device else { return "Unknown" }
        return device.supportsBCTextureCompression ? "Native BC supported" : "Native BC unavailable"
    }
    var memoryText: String {
        String(format: "%.2f GB", Double(os_proc_available_memory()) / 1_073_741_824)
    }
    var thermalText: String {
        switch ProcessInfo.processInfo.thermalState {
        case .nominal: return "Nominal"
        case .fair: return "Fair"
        case .serious: return "Serious"
        case .critical: return "Critical"
        @unknown default: return "Unknown"
        }
    }

    // This test uses an original, procedural checkerboard. It does not
    // load game data, require a license key or emulate a particular game.
    func run() {
        guard !busy else { return }
        busy = true
        status = "Running synthetic texture test"
        gpuTime = "—"
        details = []
        guard let device, let queue = device.makeCommandQueue() else {
            finish("Metal is unavailable", "—", [])
            return
        }
        let shader = """
        #include <metal_stdlib>
        using namespace metal;
        kernel void fillProbe(texture2d<float, access::write> out [[texture(0)]],
                              uint2 p [[thread_position_in_grid]]) {
            if (p.x >= out.get_width() || p.y >= out.get_height()) return;
            bool light = ((p.x / 16) ^ (p.y / 16)) & 1;
            out.write(light ? float4(1, 0, 0, 1) : float4(0, 0, 1, 1), p);
        }
        """
        do {
            let library = try device.makeLibrary(source: shader, options: nil)
            guard let function = library.makeFunction(name: "fillProbe") else {
                finish("Shader function missing", "—", [])
                return
            }
            let pipeline = try device.makeComputePipelineState(function: function)
            let size = 1024
            let desc = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm,
                                                                 width: size, height: size, mipmapped: false)
            desc.storageMode = .private
            desc.usage = [.shaderWrite, .shaderRead]
            guard let texture = device.makeTexture(descriptor: desc),
                  let readback = device.makeBuffer(length: size * size * 4, options: .storageModeShared),
                  let command = queue.makeCommandBuffer(),
                  let compute = command.makeComputeCommandEncoder() else {
                finish("Texture allocation or command creation failed", "—", [])
                return
            }
            compute.setComputePipelineState(pipeline)
            compute.setTexture(texture, index: 0)
            compute.dispatchThreads(MTLSize(width: size, height: size, depth: 1),
                                    threadsPerThreadgroup: MTLSize(width: 8, height: 8, depth: 1))
            compute.endEncoding()
            guard let blit = command.makeBlitCommandEncoder() else {
                finish("Readback encoder unavailable", "—", [])
                return
            }
            blit.copy(from: texture, sourceSlice: 0, sourceLevel: 0,
                      sourceOrigin: MTLOrigin(x: 0, y: 0, z: 0),
                      sourceSize: MTLSize(width: size, height: size, depth: 1),
                      to: readback, destinationOffset: 0, destinationBytesPerRow: size * 4,
                      destinationBytesPerImage: size * size * 4)
            blit.endEncoding()
            command.addCompletedHandler { [weak self] completed in
                let good: Bool
                if completed.status == .completed {
                    let bytes = readback.contents().assumingMemoryBound(to: UInt8.self)
                    good = bytes[0] == 0 && bytes[2] == 255 && bytes[3] == 255
                        && bytes[16 * 4] == 255 && bytes[16 * 4 + 2] == 0
                } else {
                    good = false
                }
                let elapsed = (completed.gpuEndTime - completed.gpuStartTime) * 1000
                let time = elapsed > 0 ? String(format: "%.2f ms", elapsed) : "Unavailable"
                let note = good ? "RGBA8 texture readback verified" : (completed.error?.localizedDescription ?? "Readback mismatch")
                DispatchQueue.main.async {
                    self?.finish(good ? "PASS" : "FAIL", time, [note, "1024 × 1024 procedural checkerboard", "No game content"])
                }
            }
            command.commit()
        } catch {
            finish("FAIL", "—", [error.localizedDescription])
        }
    }

    private func finish(_ result: String, _ time: String, _ notes: [String]) {
        status = result
        gpuTime = time
        details = notes
        busy = false
    }
}

@main
struct CompatibilityProbeApp: App {
    @StateObject private var model = ProbeModel()
    var body: some Scene {
        WindowGroup {
            NavigationStack {
                ScrollView {
                    VStack(alignment: .leading, spacing: 18) {
                        Text("UE4 / NVN compatibility")
                            .font(.title2.bold())
                        Text("Synthetic graphics test • no game content")
                            .font(.subheadline).foregroundStyle(.secondary)
                        card("Metal GPU", model.gpuName)
                        card("Texture compression", model.bcSupport)
                        TimelineView(.periodic(from: .now, by: 2)) { _ in
                            VStack(alignment: .leading, spacing: 12) {
                                card("Available process memory", model.memoryText)
                                card("Thermal state", model.thermalText)
                            }
                        }
                        card("GPU test time", model.gpuTime)
                        card("Result", model.status)
                        ForEach(model.details, id: \.self) { item in
                            Text(item).font(.footnote).foregroundStyle(.secondary)
                        }
                        Button {
                            model.run()
                        } label: {
                            Label(model.busy ? "Running test…" : "Run Metal test", systemImage: "play.fill")
                                .frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.borderedProminent)
                        .disabled(model.busy)
                    }
                    .padding(20)
                }
                .navigationTitle("Compatibility Probe")
            }
        }
    }
    private func card(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title).font(.caption).foregroundStyle(.secondary)
            Text(value).font(.headline).textSelection(.enabled)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(14)
        .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 14))
    }
}
