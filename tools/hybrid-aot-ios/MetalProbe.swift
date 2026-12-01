import Foundation
import Metal

struct MetalProbeResult {
    let status: String
    let timing: String
    let cpu: String
    let memory: String
    let passed: Bool
}

// Original, offscreen compute + perspective triangle fixture. No game assets.
enum MetalProbe {
    static func run() -> MetalProbeResult {
        do { return try measure() }
        catch {
            return MetalProbeResult(status: "FAIL: \(error.localizedDescription)",
                                    timing: "—", cpu: "—", memory: "—", passed: false)
        }
    }

    private static func measure() throws -> MetalProbeResult {
        func fail(_ message: String) -> NSError {
            NSError(domain: "MetalProbe", code: 1, userInfo: [NSLocalizedDescriptionKey: message])
        }
        guard let device = MTLCreateSystemDefaultDevice(), let queue = device.makeCommandQueue()
        else { throw fail("Metal unavailable") }
        let library = try device.makeLibrary(source: """
        #include <metal_stdlib>
        using namespace metal;
        kernel void compute_fixture(device uint *output [[buffer(0)]], uint i [[thread_position_in_grid]]) {
            if (i < 1048576u) output[i] = (i * 1664525u + 1013904223u) ^ 0xa55aa55au;
        }
        struct VertexOut { float4 position [[position]]; };
        vertex VertexOut triangle_vertex(uint i [[vertex_id]]) {
            const float3 p[3] = {float3(-0.9,-0.8,1.0), float3(0.9,-0.8,1.0), float3(0.0,1.4,2.0)};
            return {float4(p[i].xy, p[i].z * 0.5, p[i].z)};
        }
        fragment float4 triangle_fragment() { return float4(0,1,0,1); }
        """, options: nil)
        guard let computeFunction = library.makeFunction(name: "compute_fixture"),
              let vertexFunction = library.makeFunction(name: "triangle_vertex"),
              let fragmentFunction = library.makeFunction(name: "triangle_fragment")
        else { throw fail("Missing shader functions") }
        let compute = try device.makeComputePipelineState(function: computeFunction)
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = vertexFunction
        descriptor.fragmentFunction = fragmentFunction
        descriptor.colorAttachments[0].pixelFormat = .rgba8Unorm
        let render = try device.makeRenderPipelineState(descriptor: descriptor)
        let count = 1_048_576
        let size = 64
        let rowBytes = 256
        let td = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: size, height: size, mipmapped: false)
        td.storageMode = .private
        td.usage = [.renderTarget]
        guard let output = device.makeBuffer(length: count * 4, options: .storageModeShared),
              let pixels = device.makeBuffer(length: rowBytes * size, options: .storageModeShared),
              let texture = device.makeTexture(descriptor: td),
              let command = queue.makeCommandBuffer(),
              let ce = command.makeComputeCommandEncoder()
        else { throw fail("Allocation or compute encoder failed") }
        ce.setComputePipelineState(compute)
        ce.setBuffer(output, offset: 0, index: 0)
        ce.dispatchThreads(MTLSize(width: count, height: 1, depth: 1),
                           threadsPerThreadgroup: MTLSize(width: min(256, compute.maxTotalThreadsPerThreadgroup), height: 1, depth: 1))
        ce.endEncoding()
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = texture
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store
        pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1)
        guard let re = command.makeRenderCommandEncoder(descriptor: pass)
        else { throw fail("Render encoder failed") }
        re.setRenderPipelineState(render)
        re.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        re.endEncoding()
        guard let blit = command.makeBlitCommandEncoder() else { throw fail("Readback unavailable") }
        blit.copy(from: texture, sourceSlice: 0, sourceLevel: 0,
                  sourceOrigin: MTLOrigin(x: 0, y: 0, z: 0),
                  sourceSize: MTLSize(width: size, height: size, depth: 1),
                  to: pixels, destinationOffset: 0, destinationBytesPerRow: rowBytes,
                  destinationBytesPerImage: rowBytes * size)
        blit.endEncoding()
        command.commit()
        // A small CPU workload submitted while GPU work is outstanding.
        let start = DispatchTime.now().uptimeNanoseconds
        var checksum: UInt64 = 0
        for i in 0..<200_000 { checksum &+= UInt64(aot_v2_eval(UInt32(i))) }
        let elapsed = Double(DispatchTime.now().uptimeNanoseconds - start) / 1_000_000
        command.waitUntilCompleted()
        guard command.status == .completed else { throw command.error ?? fail("GPU execution failed") }

        let words = output.contents().bindMemory(to: UInt32.self, capacity: count)
        var matches = 0
        for i in 0..<count {
            let expected = (UInt32(i) &* 1664525 &+ 1013904223) ^ 0xa55aa55a
            if words[i] == expected { matches += 1 }
        }
        let bytes = pixels.contents().bindMemory(to: UInt8.self, capacity: rowBytes * size)
        let center = (size / 2) * rowBytes + (size / 2) * 4
        let renderOK = bytes[center] == 0 && bytes[center+1] == 255 && bytes[center+2] == 0
            && bytes[0] == 0 && bytes[1] == 0 && bytes[2] == 0
        let duration = (command.gpuEndTime - command.gpuStartTime) * 1000
        let timing = command.gpuStartTime > 0 && duration > 0 ? String(format: "%.3f ms", duration) : "Unavailable"
        return MetalProbeResult(status: "Compute \(matches)/\(count) · 3D triangle \(renderOK ? "PASS" : "FAIL")",
                                timing: timing,
                                cpu: String(format: "%.3f ms · ", elapsed) + String(checksum, radix: 16),
                                memory: String(format: "%.2f MiB buffers · %.2f GiB device RAM", Double(output.length + pixels.length) / 1048576, Double(ProcessInfo.processInfo.physicalMemory) / 1073741824),
                                passed: matches == count && renderOK)
    }
}
