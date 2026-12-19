from pathlib import Path
import sys, subprocess, tempfile
root = Path(__file__).resolve().parent
p = Path(sys.argv[1])
s = p.read_text()
def one(a):
    if s.count(a)!=1: raise SystemExit("Unexpected activation source: "+a)
    return s.index(a)
start = one('    NSString *message = status;')
end = one('    void (^again)(NSString *)')
one('UIAlertController *alert, void (^done)(void)')
one('weakAlert.textFields.firstObject.text')
one('code.length == 36')
one('@"redeem"')
ui = (root/'ThemeC.inc').read_text()
with tempfile.TemporaryDirectory() as d:
    out = Path(d)/'C.png'
    # Extract only the bottom left art from the approved contact sheet.
    subprocess.run(['sips','-c','510','510','--cropOffset','1026','0',str(root/'Reference.png'),'--out',str(out)],check=True)
    data = out.read_bytes()
    assert data[:4]==b'\x89PNG' and data[16:24]==bytes.fromhex('000001fe000001fe')
    ui=ui.replace('THEME_C_BYTES',',\n'.join(','.join(map(str,data[i:i+64])) for i in range(0,len(data),64)))
tail=s[end:].replace('weakAlert.textFields.firstObject.text','weakField.text')
for name,title in [('copyButton','คัดลอกรหัสเครื่อง (ระบบเดิม)'),('submit','เปิดใช้')]:
    key='[alert addAction:[UIAlertAction actionWithTitle:@"'+title+'" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {'
    one(key)
    tail=tail.replace(key,'['+name+' addAction:[UIAction actionWithHandler:^(UIAction *action) {\n        if (!weakAlert || weakAlert.isBeingDismissed) return;\n        [weakField resignFirstResponder];')
    tail=tail.replace('    }]];', '    }] forControlEvents:UIControlEventTouchUpInside];',1)
assert tail.count('forControlEvents:UIControlEventTouchUpInside')==2
result=s[:start].replace('UIAlertController *alert, void (^done)(void)','UIViewController *alert, void (^done)(void)')+ui+tail
assert result[result.index('static void NRActivate('):]==s[s.index('static void NRActivate('):]
p.write_text(result)
