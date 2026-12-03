import SwiftUI
import UIKit

private struct ButtonSilhouette:Shape {
    let form:ButtonForm
    func path(in rect:CGRect)->Path {
        let s=min(rect.width,rect.height)
        let box=CGRect(x:rect.midX-s/2,y:rect.midY-s/2,width:s,height:s)
        switch form {
        case .roundedSquare:return Path(roundedRect:box,cornerRadius:s*0.20)
        case .capsule:
            return Path(roundedRect:CGRect(x:box.minX,y:box.midY-s*0.32,width:s,height:s*0.64),cornerRadius:s*0.32)
        case .diamond,.octagon:
            var path=Path()
            let n=form == .diamond ? 4:8
            let phase=form == .diamond ? -Double.pi/2:Double.pi/8
            for i in 0..<n {
                let a=phase+Double(i)*2*Double.pi/Double(n)
                let p=CGPoint(x:box.midX+CGFloat(cos(a))*s/2,y:box.midY+CGFloat(sin(a))*s/2)
                if i==0 {path.move(to:p)} else {path.addLine(to:p)}
            }
            path.closeSubpath();return path
        default:return Path(ellipseIn:box)
        }
    }
}

struct StyledButtonArtwork:View {
    let slot:String
    let profile:ControlProfile
    let imported:UIImage?
    private var appearance:ButtonAppearance {profile.styles.resolved(slot)}
    private var pc:Bool {PCKeyboardOptions.slots.contains(slot)}
    private var defaultLabel:String {pc ? profile.input.pc.label(slot):slot}
    private var label:String {appearance.label ?? defaultLabel}
    private var glyph:ControlGlyph {
        let value=appearance.glyph ?? .automatic
        return value == .automatic ? ControlGlyph.suggested(slot):value
    }
    private var useThemeArt:Bool {
        (appearance.form ?? .theme) == .theme && (appearance.content ?? .automatic) == .automatic &&
        (appearance.tint ?? .theme) == .theme && appearance.label==nil && appearance.glyph==nil
    }
    private var form:ButtonForm {
        let value=appearance.form ?? .theme
        return value == .theme ? (pc ? .roundedSquare:.circle):value
    }
    private var rgb:UInt32 {
        if let custom=appearance.tint?.rgb{return custom}
        let pair=profile.theme.accents
        return pc ? (PCKeyboardOptions.movement.contains(slot) ? pair.warm:pair.cool) :
            (["A","L","ZL"].contains(slot) ? pair.warm:pair.cool)
    }
    var body:some View {
        Group {
            if let imported, !pc {
                // Imported art always remains untouched and retains priority.
                ControlArtwork(name:slot,theme:profile.theme,imported:imported)
            } else if useThemeArt {
                if pc {
                    PCKeycap(label:defaultLabel,theme:profile.theme,movement:PCKeyboardOptions.movement.contains(slot))
                } else {
                    ControlArtwork(name:slot,theme:profile.theme,imported:nil)
                }
            } else {
                GeometryReader {g in
                    let s=min(g.size.width,g.size.height)
                    let accent=Color(red:Double((rgb>>16)&255)/255,green:Double((rgb>>8)&255)/255,blue:Double(rgb&255)/255)
                    let symbol=glyph.systemName
                    let mode=appearance.content ?? .automatic
                    let showIcon=form != .textOnly && symbol != nil && mode != .letters
                    let showText=form == .textOnly || mode != .icon || symbol==nil
                    let shape=ButtonSilhouette(form:form)
                    let compact=form == .capsule || form == .diamond
                    ZStack {
                        if form != .textOnly {
                            shape.fill(Color.black.opacity(form == .outline ? 0.10:0.56))
                            shape.stroke(accent.opacity(0.85),lineWidth:2)
                            shape.stroke(.white.opacity(0.12),lineWidth:1).padding(s*0.06)
                        }
                        VStack(spacing:compact ? 1:2) {
                            if showIcon,let symbol {
                                Image(systemName:symbol).font(.system(size:s*(showText ? (compact ? 0.23:0.28):0.42),weight:.semibold))
                                    .foregroundStyle(accent)
                            }
                            if showText {
                                Text(label).font(.system(size:s*(showIcon ? (compact ? 0.18:0.22):(label.count>4 ? 0.25:0.38)),weight:.semibold,design:.rounded))
                                    .lineLimit(1).minimumScaleFactor(0.55).foregroundStyle(.white)
                            }
                        }.padding(s*0.10).shadow(color:.black.opacity(0.8),radius:form == .textOnly ? 2:0)
                    }.padding(s*0.055)
                }
            }
        }.opacity(appearance.opacity ?? 1)
    }
}
