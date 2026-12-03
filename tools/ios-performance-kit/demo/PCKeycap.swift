import SwiftUI

struct PCKeycap:View {
    let label:String
    let theme:ControlTheme
    let movement:Bool
    var body:some View {
        GeometryReader {g in
            let s=min(g.size.width,g.size.height)
            let pair=theme.accents
            let rgb=movement ? pair.warm:pair.cool
            let edge=Color(red:Double((rgb>>16)&255)/255,green:Double((rgb>>8)&255)/255,blue:Double(rgb&255)/255)
            ZStack {
                RoundedRectangle(cornerRadius:s*0.15)
                    .fill(Color.black.opacity(theme == .minimal ? 0.23:0.68))
                RoundedRectangle(cornerRadius:s*0.15)
                    .strokeBorder(edge.opacity(0.75),lineWidth:1.6)
                RoundedRectangle(cornerRadius:s*0.11)
                    .strokeBorder(Color.white.opacity(0.13),lineWidth:1)
                    .padding(s*0.075)
                Text(label).foregroundStyle(.white)
                    .font(.system(size:s*(label.count>4 ? 0.25:0.36),weight:.semibold,design:.monospaced))
                    .lineLimit(1).minimumScaleFactor(0.55).padding(s*0.08)
            }.padding(s*0.035)
        }
    }
}
