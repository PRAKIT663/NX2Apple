import SwiftUI
import MetalKit
import Foundation

private struct SceneMetrics {
    var status = "Preparing Metal"
    var fps = "—"
    var cpu = "—"
    var gpu = "—"
    var asset = "—"
}

private struct SceneSettings {
    var yaw: Float = 0.65
    var pitch: Float = -0.45
    var zoom: Float = 1
    var targetFPS = 30
    var animate = true
    var running = true
}

private struct SceneMetalView: UIViewRepresentable {
    let mesh: MeshAsset
    let settings: SceneSettings
    let report: (SceneMetrics) -> Void

    func makeCoordinator() -> Renderer { Renderer(report: report) }

    func makeUIView(context: Context) -> MTKView {
        let view = MTKView(frame: .zero, device: MTLCreateSystemDefaultDevice())
        view.colorPixelFormat = .bgra8Unorm
        view.depthStencilPixelFormat = .depth32Float
        view.clearColor = MTLClearColorMake(0.025, 0.045, 0.09, 1)
        view.clearDepth = 1
        view.framebufferOnly = true
        view.contentScaleFactor = 1
        view.preferredFramesPerSecond = settings.targetFPS
        view.enableSetNeedsDisplay = false
        view.isPaused = true
        context.coordinator.settings = settings
        do {
            try context.coordinator.setup(view: view, mesh: mesh)
            view.delegate = context.coordinator
            view.isPaused = !settings.running || SceneProbe.tooHot()
        } catch {
            context.coordinator.fail(error.localizedDescription)
        }
        return view
    }

    func updateUIView(_ view: MTKView, context: Context) {
        context.coordinator.apply(settings)
        view.preferredFramesPerSecond = settings.targetFPS
        view.isPaused = !settings.running || SceneProbe.tooHot() || !context.coordinator.ready
    }

    static func dismantleUIView(_ uiView: MTKView, coordinator: Renderer) {
        uiView.isPaused = true
        uiView.delegate = nil
        coordinator.stopped = true
    }

    final class Renderer: NSObject, MTKViewDelegate {
        var settings = SceneSettings()
        var ready = false
        var stopped = false
        private let report: (SceneMetrics) -> Void
        private var queue: MTLCommandQueue?
        private var pipeline: MTLRenderPipelineState?
        private var depth: MTLDepthStencilState?
        private var vertices: MTLBuffer?
        private var indices: MTLBuffer?
        private var indexCount = 0
        private var pending = false
        private var frameNumber: UInt32 = 0
        private var spin: Float = 0
        private var lastFrame: UInt64 = 0
        private var windowStart: UInt64 = 0
        private var frames = 0
        private var cpuSum = 0.0
        private var gpuSum = 0.0
        private var gpuCount = 0
        private var metrics = SceneMetrics()

        init(report: @escaping (SceneMetrics) -> Void) { self.report = report }

        func apply(_ next: SceneSettings) {
            if settings.running != next.running || settings.targetFPS != next.targetFPS {
                lastFrame = 0; windowStart = 0; frames = 0; cpuSum = 0; gpuSum = 0; gpuCount = 0
            }
            settings = next
        }

        func fail(_ message: String) {
            ready = false
            metrics.status = "FAIL: " + message
            let snapshot = metrics
            DispatchQueue.main.async { [weak self] in
                guard let self, !self.stopped else { return }
                self.report(snapshot)
            }
        }

        func setup(view: MTKView, mesh: MeshAsset) throws {
            func issue(_ t: String) -> NSError {
                NSError(domain: "InteractiveScene", code: 1, userInfo: [NSLocalizedDescriptionKey: t])
            }
            guard let device = view.device, let queue = device.makeCommandQueue()
            else { throw issue("Metal device unavailable") }
            guard MemoryLayout<SceneVertex>.stride == 48 else { throw issue("Vertex layout mismatch") }
            let library = try device.makeLibrary(source: """
            #include <metal_stdlib>
            using namespace metal;
            struct Vertex { float4 position; float4 normal; float4 color; };
            struct Out { float4 position [[position]]; float4 color; };
            float3 rotate(float3 p, float yaw, float pitch) {
                float c = cos(yaw), s = sin(yaw);
                p = float3(c*p.x+s*p.z, p.y, -s*p.x+c*p.z);
                c = cos(pitch); s = sin(pitch);
                return float3(p.x, c*p.y-s*p.z, s*p.y+c*p.z);
            }
            vertex Out shape_vertex(uint id [[vertex_id]], const device Vertex *vertices [[buffer(0)]],
                                    constant float4 &params [[buffer(1)]],
                                    constant float &tint [[buffer(2)]]) {
                Vertex v = vertices[id];
                float3 p = rotate(v.position.xyz, params.x, params.y);
                float3 n = rotate(v.normal.xyz, params.x, params.y);
                float z = p.z + 5.0;
                float focal = 1.8 * params.z;
                float light = 0.35 + 0.65 * max(0.0, dot(n, normalize(float3(-0.4,0.8,-0.6))));
                return {float4(p.x*focal/params.w,p.y*focal,0.92*z-0.5,z),
                        float4(v.color.rgb*light*tint, 1)};
            }
            fragment float4 shape_fragment(Out in [[stage_in]]) { return in.color; }
            """, options: nil)
            let pd = MTLRenderPipelineDescriptor()
            pd.vertexFunction = library.makeFunction(name: "shape_vertex")
            pd.fragmentFunction = library.makeFunction(name: "shape_fragment")
            pd.colorAttachments[0].pixelFormat = view.colorPixelFormat
            pd.depthAttachmentPixelFormat = view.depthStencilPixelFormat
            let pipeline = try device.makeRenderPipelineState(descriptor: pd)
            let dd = MTLDepthStencilDescriptor()
            dd.depthCompareFunction = .less
            dd.isDepthWriteEnabled = true
            guard let depth = device.makeDepthStencilState(descriptor: dd) else { throw issue("Depth state unavailable") }
            let vb = mesh.vertices.withUnsafeBufferPointer { raw -> MTLBuffer? in
                guard let ptr = raw.baseAddress else { return nil }
                return device.makeBuffer(bytes: ptr, length: raw.count * MemoryLayout<SceneVertex>.stride, options: .storageModeShared)
            }
            let ib = mesh.indices.withUnsafeBufferPointer { raw -> MTLBuffer? in
                guard let ptr = raw.baseAddress else { return nil }
                return device.makeBuffer(bytes: ptr, length: raw.count * MemoryLayout<UInt16>.stride, options: .storageModeShared)
            }
            guard let vb, let ib else { throw issue("Mesh buffers unavailable") }
            self.queue = queue; self.pipeline = pipeline; self.depth = depth
            self.vertices = vb; self.indices = ib; self.indexCount = mesh.indices.count
            metrics.asset = "\(mesh.sourceBytes) B JSON · \(mesh.vertices.count) vertices · \(indexCount/3) triangles"
            metrics.status = "READY · asset bounds PASS"
            ready = true
            let snapshot = metrics
            DispatchQueue.main.async { [weak self] in
                guard let self, !self.stopped else { return }; self.report(snapshot)
            }
        }

        func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) { }

        func draw(in view: MTKView) {
            guard ready, !stopped, settings.running, !SceneProbe.tooHot(), !pending,
                  view.drawableSize.width > 0, view.drawableSize.height > 0,
                  let queue, let pipeline, let depth, let vertices, let indices,
                  let drawable = view.currentDrawable, let pass = view.currentRenderPassDescriptor
            else { return }
            let start = DispatchTime.now().uptimeNanoseconds
            // Use the previously translated, bounded AOT module in the scene.
            let seed = aot_v6_optimized(frameNumber, 17)
            guard seed == reference_v5_fixture(frameNumber, 17) else {
                fail("CPU cross-module mismatch")
                view.isPaused = true
                return
            }
            if lastFrame > 0 && settings.animate {
                spin = (spin + min(0.05, Float(Double(start - lastFrame) / 1_000_000_000)) * 0.65)
                    .truncatingRemainder(dividingBy: 6.2831853)
            }
            lastFrame = start
            frameNumber &+= 1
            var params = SIMD4<Float>(settings.yaw + spin, settings.pitch, settings.zoom,
                                      Float(view.drawableSize.width / view.drawableSize.height))
            var tint = 0.98 + Float(seed & 3) / 1500.0
            guard let command = queue.makeCommandBuffer(), let encoder = command.makeRenderCommandEncoder(descriptor: pass)
            else { fail("Render encoder unavailable"); return }
            encoder.setRenderPipelineState(pipeline)
            encoder.setDepthStencilState(depth)
            encoder.setVertexBuffer(vertices, offset: 0, index: 0)
            encoder.setVertexBytes(&params, length: MemoryLayout<SIMD4<Float>>.stride, index: 1)
            encoder.setVertexBytes(&tint, length: MemoryLayout<Float>.stride, index: 2)
            encoder.drawIndexedPrimitives(type: .triangle, indexCount: indexCount, indexType: .uint16,
                                          indexBuffer: indices, indexBufferOffset: 0)
            encoder.endEncoding()
            if SceneProbe.tooHot() { return }
            pending = true
            if windowStart == 0 { windowStart = start }
            command.present(drawable)
            let cpu = Double(DispatchTime.now().uptimeNanoseconds - start) / 1_000_000
            command.addCompletedHandler { [weak self] completed in
                let ok = completed.status == .completed
                let reason = completed.error?.localizedDescription ?? "Metal command failed"
                let gpu = completed.gpuStartTime > 0 ? (completed.gpuEndTime - completed.gpuStartTime) * 1000 : 0
                DispatchQueue.main.async {
                    guard let self, !self.stopped else { return }
                    self.pending = false
                    if !ok { self.fail(reason); return }
                    guard self.settings.running, self.windowStart != 0 else { return }
                    self.frames += 1
                    self.cpuSum += cpu
                    if gpu > 0 { self.gpuSum += gpu; self.gpuCount += 1 }
                    let now = DispatchTime.now().uptimeNanoseconds
                    let seconds = Double(now - self.windowStart) / 1_000_000_000
                    if seconds >= 0.5 {
                        self.metrics.status = "PASS · CPU result matches C"
                        self.metrics.fps = String(format: "%.1f completed FPS", Double(self.frames)/seconds)
                        self.metrics.cpu = String(format: "%.2f ms", self.cpuSum/Double(self.frames))
                        self.metrics.gpu = self.gpuCount > 0 ? String(format: "%.2f ms", self.gpuSum/Double(self.gpuCount)) : "n/a"
                        self.report(self.metrics)
                        self.windowStart = now; self.frames = 0; self.cpuSum = 0; self.gpuSum = 0; self.gpuCount = 0
                    }
                }
            }
            command.commit()
        }
    }
}

struct InteractiveSceneView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(\.scenePhase) private var phase
    @State private var mesh: MeshAsset?
    @State private var errorText: String?
    @State private var settings = SceneSettings()
    @State private var metrics = SceneMetrics()
    @State private var thermal = ProcessInfo.processInfo.thermalState

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Text("V8 · Spectrum Lab").font(.title.bold())
                    Text("Original interactive Metal scene").foregroundStyle(.secondary)
                    if let mesh {
                        SceneMetalView(mesh: mesh, settings: effectiveSettings) { metrics = $0 }
                            .frame(height: 340)
                            .clipShape(RoundedRectangle(cornerRadius: 22))
                    } else if let errorText {
                        Text(errorText).foregroundStyle(.red)
                    } else { ProgressView() }
                    Text(metrics.asset).font(.caption).foregroundStyle(.secondary)
                    Text(metrics.status).font(.headline)
                    HStack {
                        stat("Completed FPS", metrics.fps)
                        stat("CPU encode", metrics.cpu)
                        stat("GPU", metrics.gpu)
                    }
                    Text("Thermal: " + SceneProbe.thermalName(thermal))
                        .foregroundStyle(thermal == .serious || thermal == .critical ? Color.orange : Color.secondary)
                    if thermal == .serious || thermal == .critical {
                        Text("Scene paused for thermal protection.").foregroundStyle(.orange)
                    }
                    Toggle("Auto-rotate", isOn: $settings.animate)
                    Toggle("Run scene", isOn: $settings.running)
                    Picker("Target FPS", selection: $settings.targetFPS) {
                        Text("30 FPS").tag(30); Text("60 FPS").tag(60)
                    }.pickerStyle(.segmented)
                    Text("Rotation").font(.subheadline)
                    Slider(value: $settings.yaw, in: -3.14...3.14)
                    Text("Tilt").font(.subheadline)
                    Slider(value: $settings.pitch, in: -1.35...1.35)
                    Text("Zoom").font(.subheadline)
                    Slider(value: $settings.zoom, in: 0.65...1.55)
                    Button("Reset view") {
                        settings.yaw = 0.65; settings.pitch = -0.45; settings.zoom = 1
                    }.buttonStyle(.bordered)
                    Text("A small original scene, not a Windows game. FPS counts completed Metal submissions, not actual display refresh or game performance.")
                        .font(.footnote).foregroundStyle(.secondary)
                }.padding(20)
            }
            .navigationTitle("Interactive 3D")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
            .onAppear {
                thermal = ProcessInfo.processInfo.thermalState
                do {
                    guard let url = Bundle.main.url(forResource: "SceneFixture", withExtension: "json")
                    else { throw NSError(domain: "SceneFixture", code: 1, userInfo: [NSLocalizedDescriptionKey: "SceneFixture.json missing"]) }
                    mesh = try MeshAsset.load(url: url)
                } catch { errorText = "FAIL: " + error.localizedDescription }
            }
            .onReceive(NotificationCenter.default.publisher(for: ProcessInfo.thermalStateDidChangeNotification)) { _ in
                thermal = ProcessInfo.processInfo.thermalState
            }
        }
    }

    private var effectiveSettings: SceneSettings {
        var copy = settings
        copy.running = settings.running && phase == .active && thermal != .serious && thermal != .critical
        return copy
    }

    private func stat(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title).font(.caption2).foregroundStyle(.secondary)
            Text(value).font(.caption.monospacedDigit().bold()).lineLimit(2)
        }.frame(maxWidth: .infinity, alignment: .leading).padding(10)
            .background(.thinMaterial, in: RoundedRectangle(cornerRadius: 12))
    }
}
