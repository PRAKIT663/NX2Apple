/// Pirate Warriors 4: the cover (front_ios.m pw_cover_bytes) on the left or the top, deep sea behind the settings, ember for what can be pressed.
private enum PWStyle {
    static let ember = Color(red: 1, green: 0.541, blue: 0.298)
    static let ink = Color(red: 0.024, green: 0.075, blue: 0.122)
    static let cover: UIImage? = {
        var length: Int32 = 0
        guard let bytes = pw_cover_bytes(&length), length > 0 else { return nil }
        return UIImage(data: Data(bytes: bytes, count: Int(length)))
    }()
}

private struct PWBackdrop: View {
    var body: some View {
        GeometryReader { g in
            let wide = g.size.width >= g.size.height
            let w = wide ? g.size.width * 0.47 : g.size.width, h = wide ? g.size.height : g.size.height * 0.42
            ZStack(alignment: .topLeading) {
                PWStyle.ink
                if let cover = PWStyle.cover {
                    Image(uiImage: cover).resizable().scaledToFill()
                        .frame(width: w, height: h).clipped()
                        .overlay(LinearGradient(stops: [.init(color: .clear, location: 0.72), .init(color: PWStyle.ink, location: 1)],
                                                startPoint: wide ? .leading : .top, endPoint: wide ? .trailing : .bottom))
                        .accessibilityHidden(true)
                }
            }
        }
    }
}

private struct PWPlayStyle: ButtonStyle {
    @Environment(\.isEnabled) private var enabled
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.title3.weight(.bold)).foregroundStyle(PWStyle.ink)
            .frame(maxWidth: 260, minHeight: 50)
            .background(PWStyle.ember.opacity(configuration.isPressed ? 0.7 : enabled ? 1 : 0.4), in: Capsule())
    }
}
