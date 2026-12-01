import Foundation
import Metal

struct SceneProbeResult: Sendable {
    let status: String
    let quick: String
    let low: String
    let high: String
    let thermal: String
    let memory: String
    let passed: Bool
    let partial: Bool
}

// Original texture/depth fixture. Offscreen throughput is not display FPS.
enum SceneProbe {
    private static let frames = 120
    private static let shader = """
    #include <metal_stdlib>
    using namespace metal;
    struct VertexOut { float4 position [[position]]; float2 uv; };
    vertex VertexOut tile_vertex(uint v [[vertex_id]], uint instance [[instance_id]],
                                 constant float4& p [[buffer(0)]]) {
        const float2 quad[6] = {float2(0,0), float2(1,0), float2(0,1),
                               float2(0,1), float2(1,0), float2(1,1)};
        uint grid = uint(p.w);
        float2 tile = float2(float(instance % grid), float(instance / grid));
        float2 xy = ((tile + quad[v]) / p.w * 2.0 - 1.0) * p.x;
        return {float4(xy, p.y, 1.0), quad[v]};
    }
    fragment float4 tile_fragment(VertexOut in [[stage_in]],
                                  texture2d<float> tex [[texture(0)]],
                                  constant float4& p [[buffer(0)]]) {
        constexpr sampler s(coord::normalized, address::clamp_to_edge,
                            filter::nearest, mip_filter::nearest);
        float4 color = tex.sample(s, in.uv, level(p.z));
        if (color.a < 0.5) discard_fragment();
        return color;
    }
    """

    private struct Profile {
        let description: String
        let passed: Bool
        let partial: Bool
        let bytes: Int
    }

    static func run(quickOnly: Bool = false) -> SceneProbeResult {
        let before = thermalName(ProcessInfo.processInfo.thermalState)
        if isCritical() {
            return SceneProbeResult(status: "INCOMPLETE (critical thermal state)", quick: "Skipped", low: "Skipped", high: "Skipped",
                                    thermal: before, memory: "—", passed: false, partial: true)
        }
        do {
            guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue()
            else { throw error("Metal unavailable") }
            let library = try device.makeLibrary(source: shader, options: nil)
            let pd = MTLRenderPipelineDescriptor()
            pd.vertexFunction = library.makeFunction(name: "tile_vertex")
            pd.fragmentFunction = library.makeFunction(name: "tile_fragment")
            pd.colorAttachments[0].pixelFormat = .rgba8Unorm
            pd.depthAttachmentPixelFormat = .depth32Float
            let pipeline = try device.makeRenderPipelineState(descriptor: pd)
            let dd = MTLDepthStencilDescriptor()
            dd.depthCompareFunction = .less
            dd.isDepthWriteEnabled = true
            guard let depthState = device.makeDepthStencilState(descriptor: dd)
            else { throw error("Depth state unavailable") }
            let td = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: 4, height: 4, mipmapped: true)
            td.storageMode = .shared
            td.usage = .shaderRead
            guard let source = device.makeTexture(descriptor: td)
            else { throw error("Texture unavailable") }
            // Red base, green mip 1, transparent blue mip 2.
            let colors: [[UInt8]] = [[255, 0, 0, 255], [0, 255, 0, 255], [0, 0, 255, 0]]
            for level in 0..<3 {
                let side = 4 >> level
                let bytes = Array(repeating: colors[level], count: side * side).flatMap { $0 }
                bytes.withUnsafeBytes { raw in
                    source.replace(region: MTLRegionMake2D(0, 0, side, side), mipmapLevel: level,
                                   withBytes: raw.baseAddress!, bytesPerRow: side * 4)
                }
            }
            let quick = try profile(device, queue, pipeline, depthState, source, width: 64, height: 64, quick: true)
            if quickOnly || tooHot() || !quick.passed {
                let incomplete = quick.passed || quick.partial
                return SceneProbeResult(status: incomplete ? "INCOMPLETE (full test deferred)" : "FAIL",
                                        quick: quick.description, low: "Skipped (full test deferred)", high: "Skipped (full test deferred)",
                                        thermal: before + " → " + thermalName(ProcessInfo.processInfo.thermalState),
                                        memory: String(format: "%.2f MiB logical targets/readback", Double(quick.bytes + 84) / 1048576),
                                        passed: false, partial: incomplete)
            }
            let low = try profile(device, queue, pipeline, depthState, source, width: 640, height: 360)
            let high = try profile(device, queue, pipeline, depthState, source, width: 1280, height: 720)
            let partial = (low.partial || high.partial) && (low.passed || low.partial) && (high.passed || high.partial)
            let ok = low.passed && high.passed
            return SceneProbeResult(status: ok ? "PASS" : (partial ? "INCOMPLETE (thermal/time limit)" : "FAIL"),
                                    quick: quick.description, low: low.description, high: high.description,
                                    thermal: before + " → " + thermalName(ProcessInfo.processInfo.thermalState),
                                    memory: String(format: "%.2f MiB peak logical targets/readback", Double(max(low.bytes, high.bytes) + 84) / 1048576),
                                    passed: ok, partial: partial)
        } catch {
            return SceneProbeResult(status: "FAIL: \(error.localizedDescription)", quick: "—", low: "—", high: "—",
                                    thermal: before + " → " + thermalName(ProcessInfo.processInfo.thermalState),
                                    memory: "—", passed: false, partial: false)
        }
    }

    private static func profile(_ device: MTLDevice, _ queue: MTLCommandQueue,
                                _ pipeline: MTLRenderPipelineState, _ depthState: MTLDepthStencilState,
                                _ source: MTLTexture, width: Int, height: Int, quick: Bool = false) throws -> Profile {
        if isCritical() || (!quick && tooHot()) { return Profile(description: "Skipped (thermal limit)", passed: false, partial: true, bytes: 0) }
        let colorD = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: width, height: height, mipmapped: false)
        colorD.storageMode = .private
        colorD.usage = .renderTarget
        let depthD = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .depth32Float, width: width, height: height, mipmapped: false)
        depthD.storageMode = .private
        depthD.usage = .renderTarget
        let row = ((width * 4 + 255) / 256) * 256
        let bytes = width * height * 8 + row * height
        guard let color = device.makeTexture(descriptor: colorD),
              let depth = device.makeTexture(descriptor: depthD),
              let pixels = device.makeBuffer(length: row * height, options: .storageModeShared)
        else { throw error("Scene allocation failed") }
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = color
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store
        pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1)
        pass.depthAttachment.texture = depth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .dontCare
        pass.depthAttachment.clearDepth = 1.0
        var wall = [Double]()
        var gpu = [Double]()
        let begin = DispatchTime.now().uptimeNanoseconds
        var checksum: UInt64 = 0
        let measuredFrames = quick ? 1 : frames
        let warmup = quick ? 0 : 3
        let grid: Float = quick ? 1 : 16
        for frame in 0..<(measuredFrames + warmup) {
            if isCritical() || (!quick && tooHot()) || DispatchTime.now().uptimeNanoseconds - begin > 8_000_000_000 { break }
            let start = DispatchTime.now().uptimeNanoseconds
            guard let command = queue.makeCommandBuffer(), let encoder = command.makeRenderCommandEncoder(descriptor: pass)
            else { throw error("Scene encoder failed") }
            encoder.setRenderPipelineState(pipeline)
            encoder.setDepthStencilState(depthState)
            encoder.setFragmentTexture(source, index: 0)
            // Near green first, far red second (depth must preserve green).
            // Last, a closer transparent layer must discard rather than overwrite.
            for var p in [SIMD4<Float>(0.5, 0.2, 1, grid), SIMD4<Float>(1, 0.7, 0, grid), SIMD4<Float>(1, 0.1, 2, grid)] {
                encoder.setVertexBytes(&p, length: MemoryLayout<SIMD4<Float>>.stride, index: 0)
                encoder.setFragmentBytes(&p, length: MemoryLayout<SIMD4<Float>>.stride, index: 0)
                encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 6, instanceCount: quick ? 1 : 256)
            }
            encoder.endEncoding()
            if isCritical() || (!quick && tooHot()) { break }
            command.commit()
            // Fixed native CPU work while the submitted GPU work is outstanding.
            if !quick && !tooHot() {
                for i in 0..<20_000 { checksum &+= UInt64(aot_v2_eval(UInt32(i))) }
            }
            command.waitUntilCompleted()
            guard command.status == .completed else { throw command.error ?? error("Scene frame failed") }
            if frame >= warmup {
                wall.append(Double(DispatchTime.now().uptimeNanoseconds - start) / 1_000_000)
                let g = (command.gpuEndTime - command.gpuStartTime) * 1000
                if command.gpuStartTime > 0 && g > 0 { gpu.append(g) }
            }
        }
        guard !wall.isEmpty else {
            return Profile(description: "No measured frames (thermal/time limit)", passed: false, partial: true, bytes: bytes)
        }
        if isCritical() || (!quick && tooHot()) {
            return Profile(description: "Stopped before readback (thermal limit)", passed: false, partial: true, bytes: bytes)
        }
        guard let copy = queue.makeCommandBuffer(), let blit = copy.makeBlitCommandEncoder()
        else { throw error("Scene readback failed") }
        blit.copy(from: color, sourceSlice: 0, sourceLevel: 0,
                  sourceOrigin: MTLOrigin(x: 0, y: 0, z: 0),
                  sourceSize: MTLSize(width: width, height: height, depth: 1),
                  to: pixels, destinationOffset: 0, destinationBytesPerRow: row,
                  destinationBytesPerImage: row * height)
        blit.endEncoding()
        if isCritical() || (!quick && tooHot()) {
            return Profile(description: "Stopped before readback (thermal limit)", passed: false, partial: true, bytes: bytes)
        }
        copy.commit()
        copy.waitUntilCompleted()
        guard copy.status == .completed else { throw copy.error ?? error("Scene readback failed") }
        let data = pixels.contents().bindMemory(to: UInt8.self, capacity: row * height)
        func pixel(_ x: Int, _ y: Int, _ r: UInt8, _ g: UInt8) -> Bool {
            let i = y * row + x * 4
            return data[i] == r && data[i+1] == g && data[i+2] == 0 && data[i+3] == 255
        }
        let correct = pixel(width/2, height/2, 0, 255)
            && pixel(width/8, height/8, 255, 0)
            && pixel(width*7/8, height*7/8, 255, 0)
        if quick {
            return Profile(description: correct ? "PASS · 64 × 64, one frame" : "FAIL · pixel mismatch",
                           passed: correct, partial: false, bytes: bytes)
        }
        let complete = wall.count == frames
        let mean = wall.reduce(0, +) / Double(wall.count)
        let sorted = wall.sorted()
        let p95 = sorted[max(0, Int(ceil(Double(sorted.count) * 0.95)) - 1)]
        let gpuMean = gpu.isEmpty ? "n/a" : String(format: "%.2f ms", gpu.reduce(0, +) / Double(gpu.count))
        let summary = String(format: "%d/%d frames · %.1f offscreen FPS\nMean %.2f ms · P95 %.2f ms\nGPU %@ · Pixels %@\nCPU checksum %@",
                             wall.count, frames, 1000/mean, mean, p95, gpuMean,
                             correct ? "PASS" : "FAIL", String(checksum, radix: 16))
        return Profile(description: summary, passed: correct && complete, partial: correct && !complete, bytes: bytes)
    }

    static func isCritical() -> Bool {
        ProcessInfo.processInfo.thermalState == .critical
    }

    static func tooHot() -> Bool {
        let t = ProcessInfo.processInfo.thermalState
        return t == .serious || t == .critical
    }

    static func thermalName(_ state: ProcessInfo.ThermalState) -> String {
        switch state {
        case .nominal: return "Nominal"
        case .fair: return "Fair"
        case .serious: return "Serious"
        case .critical: return "Critical"
        @unknown default: return "Unknown"
        }
    }

    private static func error(_ message: String) -> NSError {
        NSError(domain: "SceneProbe", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
    }
}
