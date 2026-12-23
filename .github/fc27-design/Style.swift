/// FC 27: the cover (front_ios.m fc_cover_bytes) on the left or the top, night green behind the settings, volt for what can be pressed.
private enum FCStyle {
    static let volt = Color(red: 0.831, green: 1, blue: 0.227)
    static let ink = Color(red: 0.016, green: 0.063, blue: 0.047)
    static let cover: UIImage? = {
        var length: Int32 = 0
        guard let bytes = fc_cover_bytes(&length), length > 0 else { return nil }
        return UIImage(data: Data(bytes: bytes, count: Int(length)))
    }()
}

private struct FCBackdrop: View {
    var body: some View {
        GeometryReader { g in
            let wide = g.size.width >= g.size.height
            let w = wide ? g.size.width * 0.47 : g.size.width, h = wide ? g.size.height : g.size.height * 0.42
            ZStack(alignment: .topLeading) {
                FCStyle.ink
                if let cover = FCStyle.cover {
                    Image(uiImage: cover).resizable().scaledToFill()
                        .frame(width: w, height: h).clipped()
                        .overlay(LinearGradient(stops: [.init(color: .clear, location: 0.72), .init(color: FCStyle.ink, location: 1)],
                                                startPoint: wide ? .leading : .top, endPoint: wide ? .trailing : .bottom))
                        .accessibilityHidden(true)
                }
            }
        }
    }
}

private struct FCPlayStyle: ButtonStyle {
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.title3.weight(.bold)).foregroundStyle(FCStyle.ink)
            .frame(maxWidth: 260, minHeight: 50)
            .background(FCStyle.volt.opacity(configuration.isPressed ? 0.7 : enabled ? 1 : 0.4), in: Capsule())
    }
}
