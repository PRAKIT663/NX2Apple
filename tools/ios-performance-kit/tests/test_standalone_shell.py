#!/usr/bin/env python3
import hashlib
import pathlib
import sys
import tempfile

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'shell'))
import prepare_shell

root=prepare_shell.ROOT
original=root/'frontend-ios/Shell/App/ShellApp.swift'
previous=hashlib.sha256(original.read_bytes()).digest()
with tempfile.TemporaryDirectory() as d:
    folder=pathlib.Path(d)/'app'
    prepare_shell.prepare(folder,pathlib.Path(d)/'EmberRuntimeControls.framework',26)
    project=(folder/'project.yml').read_text()
    shell=(folder/'Shell/ShellApp.swift').read_text()
    canvas=(folder/'Shell/RuntimeShellCanvas.swift').read_text()
    assert 'RuntimeShellContainer(library: ShellHostView(model: model))' in shell
    assert 'EngineGameLauncher()' in shell
    assert 'org.runtime.emberenergy.frameworktest' in project
    assert 'CURRENT_PROJECT_VERSION: 20' in project
    assert project.count('- framework:')==1, 'Only the control framework may be embedded'
    assert 'link: true' in project and 'EmberRuntimeControls.framework' in project
    assert 'DM_SHELL_FRAMEWORKS' not in project
    assert 'configureRenderer(height:renderHeight,fps:renderFPS)' in canvas
    assert 'sceneView.contentScaleFactor=scale' in canvas
    assert 'DemoAccess' not in canvas and '@main' not in canvas
    assert not any((folder/'Shell').glob('*DemoAccess*'))
    for src in (folder/'Package/Sources').rglob('*.swift'):
        s=src.read_text()
        assert 'if #available(iOS 27' not in s,src
        assert '@available(iOS 27' not in s,src
    assert hashlib.sha256(original.read_bytes()).digest()==previous
print('PASS: standalone project uses the original library, preserves source and embeds only generic controls')
