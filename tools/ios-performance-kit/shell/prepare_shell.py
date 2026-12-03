#!/usr/bin/env python3
"""Generate a standalone NX2Apple shell from the existing app and package.

No game framework or data is built or embedded. The original checkout stays
unchanged. On an SDK older than iOS 27, keep the upstream iOS 26 fallback
branches in the generated package instead of compiling unavailable symbols.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil

HERE=Path(__file__).resolve().parent
KIT=HERE.parent
ROOT=KIT.parent.parent


def matching_brace(s, left):
    depth=0
    for i in range(left,len(s)):
        if s[i]=='{': depth+=1
        elif s[i]=='}':
            depth-=1
            if depth==0: return i
    raise ValueError('Unmatched Swift block')


def ios26_fallback(text):
    count=0
    # All 27-only declarations in the pinned shared package are full methods.
    marker=re.compile(r'(?m)^[ \t]*@available\(iOS 27[^\n]*\)\n[ \t]*(?:private )?(?:static )?func ')
    while (m:=marker.search(text)):
        end=matching_brace(text,text.index('{',m.end()))+1
        text=text[:m.start()]+text[end:]
        count+=1
    marker=re.compile(r'\bif #available\(iOS 27[^\n{]*\)[^{]*\{')
    while (m:=marker.search(text)):
        start=m.start();left=m.end()-1;right=matching_brace(text,left)
        tail=re.match(r'\s*else\s*',text[right+1:])
        if not tail:
            text=text[:start]+text[right+1:]
        else:
            next_start=right+1+tail.end()
            if text.startswith('if ',next_start):
                # Leave the next conditional to be processed (or the iOS 26 branch).
                text=text[:start]+text[next_start:]
            elif text[next_start]=='{':
                end=matching_brace(text,next_start)
                text=text[:start]+text[next_start+1:end]+text[end+1:]
            else: raise ValueError('Unrecognized conditional fallback')
        count+=1
    return text,count


def one(s,before,after):
    if s.count(before)!=1: raise ValueError('Unrecognized source anchor: '+before[:80])
    return s.replace(before,after,1)


def prepare(output, framework, sdk):
    if output.exists() and any(output.iterdir()): raise ValueError('Output must be a new/empty folder')
    output.mkdir(parents=True,exist_ok=True)
    package=output/'Package'
    shutil.copytree(ROOT/'frontend-ios',package,ignore=shutil.ignore_patterns('.build','__pycache__','*.xcuserstate'))
    removed=0
    if sdk<27:
        for path in (package/'Sources').rglob('*.swift'):
            s,n=ios26_fallback(path.read_text())
            if n:path.write_text(s);removed+=n
    print(f'Prepared original NX2Apple Swift package, SDK {sdk}, unavailable branches omitted: {removed}')
    shell=output/'Shell';shutil.copytree(package/'Shell/App',shell)
    p=shell/'ShellApp.swift'
    p.write_text(one(p.read_text(),'UIHostingController(rootView: ShellHostView(model: model))',
                     'UIHostingController(rootView: RuntimeShellContainer(library: ShellHostView(model: model)))'))
    for path in (HERE/'RuntimeShellContainer.swift',HERE/'ShellOfflineAccess.swift',
                 KIT/'demo/PerformanceProfiles.swift',KIT/'demo/RuntimeDiagnostics.swift',
                 ROOT/'tools/offline-license-kit/OfflineLicense.swift'):
        shutil.copyfile(path,shell/path.name)
    # Shared original scene/controller implementation, without test activation UI or @main.
    canvas=(KIT/'runtime/RuntimeFrameworkHostDemo.swift').read_text().split('struct RuntimeFrameworkTestView:View {',1)[0]
    canvas=one(canvas,'    private let sceneView=SCNView()','    private let sceneView=SCNView()\n    private var requestedHeight=720,requestedFPS=60')
    canvas=one(canvas,'        let size=sceneView.bounds.size','        applyRenderScale()\n        let size=sceneView.bounds.size')
    canvas=one(canvas,'    func shutdown(){','''    func configureRenderer(height:Int,fps:Int) {
        requestedHeight=height;requestedFPS=fps == 60 ? 60:30
        sceneView.preferredFramesPerSecond=requestedFPS
        link?.preferredFramesPerSecond=requestedFPS
        applyRenderScale()
    }
    private func applyRenderScale() {
        let short=min(sceneView.bounds.width,sceneView.bounds.height)
        guard short>0 else{return}
        let native=sceneView.window?.screen.scale ?? UIScreen.main.scale
        let scale=requestedHeight<0 ? native:min(native,max(0.5,CGFloat(requestedHeight)/short))
        if abs(sceneView.contentScaleFactor-scale)>0.001 {sceneView.contentScaleFactor=scale;sceneView.setNeedsDisplay()}
    }
    func shutdown(){''')
    canvas=one(canvas,'            display.add(to:.main,forMode:.common);link=display','            display.preferredFramesPerSecond=requestedFPS\n            display.add(to:.main,forMode:.common);link=display')
    canvas=one(canvas,'    let settingsRequest:Int\n    func makeUIViewController','    let settingsRequest:Int\n    let renderHeight:Int,renderFPS:Int\n    func makeUIViewController')
    canvas=one(canvas,'        c.apply(authorized:authorized,foreground:foreground,request:settingsRequest)','        c.apply(authorized:authorized,foreground:foreground,request:settingsRequest)\n        c.configureRenderer(height:renderHeight,fps:renderFPS)')
    assert '@main' not in canvas and 'DemoAccess' not in canvas
    (shell/'RuntimeShellCanvas.swift').write_text(canvas)
    gen=output/'Gen';(gen/'dm').mkdir(parents=True);(gen/'dm/README.txt').write_text('Standalone shell. No game content.\n')
    (gen/'Assets.xcassets').mkdir();(gen/'Assets.xcassets/Contents.json').write_text(json.dumps({'info':{'author':'xcode','version':1}}))
    (gen/'dm.xcconfig').write_text('')
    spec=(package/'Shell/project-shell.yml').read_text()
    spec=re.sub(r'(?m)^(\s*)# @FRAMEWORKS@.*$',lambda m:f'{m[1]}- framework: "{framework.resolve()}"\n{m[1]}  embed: true\n{m[1]}  link: true\n{m[1]}  codeSign: false',spec,count=1)
    # Keep the original controller-test bundle ID to preserve its saved control
    # profiles when installed with the same signing identity. Never reuse game IDs.
    replacements={'DM_SHELL_PACKAGE':str(package), 'DM_BUNDLE_ID':'org.runtime.emberenergy.frameworktest',
                  'DM_TEAM_ID':'0000000000','DM_SHELL_NAME':'NX2Apple','DM_APP_VERSION':'2.0'}
    for key,value in replacements.items():spec=spec.replace('${'+key+'}',value)
    # The real shell requires iOS 26; no engine C code is linked into this binary.
    spec=one(spec,'CURRENT_PROJECT_VERSION: 2.0','CURRENT_PROJECT_VERSION: 20')
    spec=one(spec,'OTHER_CFLAGS: $(inherited) -mcpu=apple-a18','OTHER_CFLAGS: $(inherited) -mcpu=apple-a14')
    # Optional issuer configuration contains public information only. Neither
    # a signing private key nor any game/activation data is copied into the IPA.
    endpoint=os.environ.get('NX_SHELL_OFFLINE_ENDPOINT','');pin=os.environ.get('NX_SHELL_OFFLINE_PUBLIC_KEY','')
    spec=one(spec,'        CFBundleDisplayName: NX2Apple', '        CFBundleDisplayName: NX2Apple\n        NXOfflineEndpoint: '+json.dumps(endpoint)+'\n        NXOfflinePublicKey: '+json.dumps(pin))
    # The original icon preparation expects the package variable in this path.
    spec=spec.replace(f'- path: {package}/AppIcon.icon','- path: ${DM_SHELL_PACKAGE}/AppIcon.icon')
    (output/'project.yml').write_text(spec)
    print(f'Generated app project; existing ShellHost and ShellUI source, control-only framework, no game framework: {output}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('framework',type=Path);p.add_argument('--sdk',type=int,default=26)
    a=p.parse_args();prepare(a.output.resolve(),a.framework.resolve(),a.sdk)
