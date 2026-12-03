"""Draw original low-glare, labeled controller artwork from vector-like primitives."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math, argparse
ROOT=Path(__file__).resolve().parent
SPEC={
"A":("blade","#bca486"),"B":("step","#91aeb7"),"X":("burst","#ad9cbb"),"Y":("rush","#92ac97"),
"L":("pair","#bfaf90"),"R":("cycle","#a7a8bc"),"ZL":("shield","#90aaba"),"ZR":("flame","#be9279"),
"LS":("aim","#a4b8b5"),"RS":("aim","#b8a58d"),"DLEFT":("left","#b8a58d"),"DUP":("up","#b8a58d"),
"DRIGHT":("right","#b8a58d"),"DDOWN":("down","#b8a58d"),"PAUSE":("pause","#c7b79b"),
"MINUS":("minus","#c7b79b"),"PLUS":("plus","#c7b79b"),"GEAR":("gear","#c7b79b"),
"STICK_RING":("ring","#829d95"),"STICK_KNOB":("knob","#829d95")}
def render(name,kind,accent,fontpath):
    S=3; im=Image.new("RGBA",(160*S,160*S)); d=ImageDraw.Draw(im)
    font=ImageFont.truetype(fontpath,23*S)
    def line(pts,fill=accent,w=6):d.line([(int(x*S),int(y*S)) for x,y in pts],fill=fill,width=w*S,joint="curve")
    def poly(pts,fill):d.polygon([(int(x*S),int(y*S)) for x,y in pts],fill=fill)
    def ell(box,fill=None,outline=None,w=1):d.ellipse(tuple(int(v*S) for v in box),fill=fill,outline=outline,width=w*S)
    def arc(box,a,b,fill=accent,w=5):d.arc(tuple(int(v*S) for v in box),a,b,fill=fill,width=w*S)
    edge="#82715b"; panel=(24,29,33,216); letter="#f0e9df"
    if kind=="ring":
        ell((7,7,153,153),None,"#5a5346",3);ell((14,14,146,146),None,edge,3)
        for i in range(4):
            t=i*math.pi/2;x=80+69*math.cos(t);y=80+69*math.sin(t)
            ell((x-2,y-2,x+2,y+2),accent)
    elif kind=="knob":
        ell((27,27,133,133),panel,edge,4);ell((41,41,119,119),None,accent,3);ell((51,51,109,109),(39,49,50,230))
    else:
        ell((13,13,147,147),panel,edge,4);ell((20,20,140,140),None,"#4f514e",1)
        if kind=="blade":
            poly([(51,94),(96,49),(112,45),(107,61),(63,104)],accent);line([(46,86),(71,111)],letter,4);line([(42,113),(56,99)],accent,5)
        elif kind=="step":
            line([(52,75),(80,50),(108,75)],accent,7);line([(52,97),(80,71),(108,97)],letter,5)
        elif kind=="burst":
            poly([(80+(29 if i%2==0 else 10)*math.cos(math.pi*i/6),72+(29 if i%2==0 else 10)*math.sin(math.pi*i/6)) for i in range(12)],accent)
        elif kind=="rush":
            line([(47,87),(75,55),(105,81),(76,104)],accent,7);line([(41,69),(62,53)],letter,4)
        elif kind=="shield":
            poly([(80,43),(108,53),(107,80),(96,98),(80,109),(64,98),(53,80),(52,53)],accent)
            poly([(80,52),(99,59),(98,79),(80,99),(62,79),(61,59)],panel)
        elif kind=="flame":
            poly([(81,41),(98,59),(96,75),(106,66),(113,86),(103,103),(80,109),(59,102),(49,83),(62,65),(65,78),(76,62)],accent)
        elif kind=="pair":
            ell((49,48,76,75),accent);ell((84,48,111,75),accent);arc((42,71,84,108),180,360,accent,6);arc((76,71,118,108),180,360,accent,6)
        elif kind=="cycle":
            arc((46,42,114,110),40,304,accent,7);poly([(92,40),(116,44),(106,65)],accent)
        elif kind=="aim":
            ell((53,46,107,100),None,accent,4);line([(80,38),(80,58)],accent,4);line([(80,88),(80,108)],accent,4);line([(45,73),(63,73)],accent,4);line([(97,73),(115,73)],accent,4)
        elif kind in ("left","right","up","down"):
            angle={"right":0,"down":math.pi/2,"left":math.pi,"up":-math.pi/2}[kind]
            pts=[(-15,-17),(16,0),(-15,17)]
            poly([(80+x*math.cos(angle)-y*math.sin(angle),80+x*math.sin(angle)+y*math.cos(angle)) for x,y in pts],accent)
        elif kind=="pause":
            poly([(63,55),(75,55),(75,105),(63,105)],accent);poly([(85,55),(97,55),(97,105),(85,105)],accent)
        elif kind in ("plus","minus"):
            line([(56,80),(104,80)],accent,8)
            if kind=="plus": line([(80,56),(80,104)],accent,8)
        elif kind=="gear":
            poly([(80+(28 if i%2==0 else 22)*math.cos(math.pi*i/12),80+(28 if i%2==0 else 22)*math.sin(math.pi*i/12)) for i in range(24)],accent)
            ell((68,68,92,92),panel)
        if name in ("A","B","X","Y","L","R","ZL","ZR","LS","RS"):
            # Large high-contrast letter; hue is never the only identification cue.
            d.text((80*S,123*S),name,font=font,fill=letter,anchor="mm")
    return im.resize((160,160),Image.Resampling.LANCZOS)
if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--font",required=True); a=p.parse_args()
    for n,(k,c) in SPEC.items(): render(n,k,c,a.font).save(ROOT/"controls"/(n+".png"))
    sheet=Image.new("RGB",(1000,900),"#20272c"); d=ImageDraw.Draw(sheet)
    d.text((500,38),"OBSIDIAN MATTE  |  ORIGINAL CONTROL SKIN",font=ImageFont.truetype(a.font,28),fill="#e1d5c4",anchor="mt")
    for i,n in enumerate(SPEC):
        x=i%5*200+20;y=i//5*205+72
        im=Image.open(ROOT/"controls"/(n+".png"));sheet.paste(im,(x,y),im)
        d.text((x+80,y+166),n,font=ImageFont.truetype(a.font,17),fill="#e1d5c4",anchor="mt")
    sheet.save(ROOT/"control-preview.png")
