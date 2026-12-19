from pathlib import Path
import sys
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
def crop_png(src, x0, y0, w, h):
    # Pure standard-library crop of an 8-bit RGB, non-interlaced PNG (no sips needed).
    import zlib, struct
    raw = src.read_bytes()
    assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    W,H,depth,ctype,_,_,inter = struct.unpack('>IIBBBBB', raw[16:29])
    assert (depth,ctype,inter)==(8,2,0) and x0+w<=W and y0+h<=H, (W,H,depth,ctype,inter)
    idat=b''; i=8
    while i<len(raw):
        n,t=struct.unpack('>I4s',raw[i:i+8])
        if t==b'IDAT': idat+=raw[i+8:i+8+n]
        i+=12+n
    z=zlib.decompress(idat); bpp=3; stride=W*bpp; prev=bytearray(stride); rows=[]
    for y in range(H):
        f=z[y*(stride+1)]; cur=bytearray(z[y*(stride+1)+1:(y+1)*(stride+1)])
        for x in range(stride):
            a_=cur[x-bpp] if x>=bpp else 0; b_=prev[x]; c_=prev[x-bpp] if x>=bpp else 0
            if f==1: cur[x]=(cur[x]+a_)&255
            elif f==2: cur[x]=(cur[x]+b_)&255
            elif f==3: cur[x]=(cur[x]+((a_+b_)>>1))&255
            elif f==4:
                pa=abs(b_-c_); pb=abs(a_-c_); pc=abs(a_+b_-2*c_)
                pr=a_ if pa<=pb and pa<=pc else (b_ if pb<=pc else c_)
                cur[x]=(cur[x]+pr)&255
            else: assert f==0
        rows.append(cur); prev=cur
    body=b''.join(b'\x00'+bytes(rows[y][x0*bpp:(x0+w)*bpp]) for y in range(y0,y0+h))
    def ch(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+ch(b'IDAT',zlib.compress(body,9))+ch(b'IEND',b'')
# Bottom-left 510x510 art of the approved contact sheet (1024x1536).
data = crop_png(root/'Reference.png', 0, 1026, 510, 510)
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
