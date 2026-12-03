#!/usr/bin/env python3
"""Create six original low-glare UI skins from geometric primitives."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math, argparse
from generate_energy_controls import SPEC
ROOT=Path(__file__).resolve().parent
# (warm, cool, light, panel, border treatment)
THEMES={
 "arctic":("8bb7ce","6c91c9","e6f0f3","1f3445","octagon"),
 "crimson":("bc6f61","a65d6e","f1e5e0","3d2329","flare"),
 "jade":("c0a16d","729c85","e5eee1","223b34","diamonds"),
 "amethyst":("ae93bc","8b86c1","ece5f1","30283d","facets"),
 "steel":("bfc3c4","829aa4","edf0ec","29333a","rivets"),
 "sandstone":("c0a275","b5bc93","f0ebd8","382e23","sun")
}
WARM={"A","L","ZL","LS","DLEFT","DUP","DRIGHT","DDOWN","GEAR","PAUSE","MINUS","PLUS","STICK_RING","STICK_KNOB"}
def rgb(h,a=255): return tuple(int(h[i:i+2],16) for i in (0,2,4))+(a,)
def generate(name,font,theme):
    warm,cool,light,panel,style=THEMES[theme];accent=rgb(warm if name in WARM else cool);fg=rgb(light)
    shade=rgb(panel,174);ink=rgb(panel,255);S=4
    img=Image.new("RGBA",(160*S,160*S));d=ImageDraw.Draw(img);kind=SPEC[name][0]
    def px(p):return tuple(round(x*S) for x in p)
    def ell(box,fill=None,outline=None,w=1):d.ellipse(px(box),fill=fill,outline=outline,width=w*S)
    def poly(points,fill):d.polygon([px(p) for p in points],fill=fill)
    def line(points,color=fg,w=5):d.line([px(p) for p in points],fill=color,width=w*S,joint="curve")
    def arc(box,a,b,c=accent,w=3):d.arc(px(box),a,b,fill=c,width=w*S)
    def label(text,y,size):d.text((80*S,y*S),text,font=ImageFont.truetype(font,size*S),anchor="mm",fill=fg)
    def radial(r,n,phase=0):return [(80+r*math.cos(phase+i*math.tau/n),80+r*math.sin(phase+i*math.tau/n)) for i in range(n)]
    def rim(radius,fill=None):
        if style=="octagon":
            points=radial(radius,8,math.pi/8)
            if fill:poly(points,fill)
            line(points+[points[0]],accent,3)
            inner=radial(radius-6,8,math.pi/8);line(inner+[inner[0]],rgb(light,70),1)
        elif style=="facets":
            points=radial(radius,12,math.pi/12)
            if fill:poly(points,fill)
            line(points+[points[0]],accent,3)
            for i,p in enumerate(points):
                if i%2==0:line([p,radial(radius-7,12,math.pi/12)[i]],rgb(light,150),2)
        else:
            b=(80-radius,80-radius,80+radius,80+radius)
            ell(b,fill,accent,3)
            ell((b[0]+6,b[1]+6,b[2]-6,b[3]-6),None,rgb(light,74),1)
            if style=="flare":
                for a in (34,124,214,304):arc((b[0]+3,b[1]+3,b[2]-3,b[3]-3),a,a+31,rgb(light,160),2)
            if style=="diamonds":
                for x,y in radial(radius-3,4):
                    poly([(x,y-3),(x+4,y),(x,y+3),(x-4,y)],rgb(warm))
            if style=="rivets":
                for x,y in radial(radius-4,8,math.pi/8):
                    ell((x-2,y-2,x+2,y+2),rgb(light,185))
            if style=="sun":
                for a in range(0,360,30):arc((b[0]+2,b[1]+2,b[2]-2,b[3]-2),a,a+9,rgb(light,160),2)
    if kind=="ring":
        rim(72,rgb(panel,52));ell((52,52,108,108),None,rgb(light,94),2)
    elif kind=="knob":
        rim(52,rgb(panel,223));ell((47,47,113,113),rgb(warm,162),rgb(light,80),2)
    else:
        rim(72,shade)
        if name in {"L","R","ZL","ZR","LS","RS"}:label(name,80,37)
        elif name in {"A","B","X","Y"}:
            label(name,42,30)
            if kind=="fist":
                poly([(45,106),(52,88),(62,81),(64,69),(76,67),(85,70),(91,66),(104,73),(113,84),(111,100),(101,111),(88,116),(74,129)],fg)
                line([(62,81),(74,93),(85,90),(90,81),(103,91)],ink,3)
                line([(70,112),(81,117)],ink,3)
            elif kind=="step":
                line([(49,94),(80,69),(111,94)],fg,8)
                line([(49,119),(80,94),(111,119)],accent,8)
            elif kind=="energy":
                ell((61,76,99,114),rgb(cool))
                arc((48,63,112,127),207,335,fg,5)
                arc((48,63,112,127),27,155,fg,5)
            elif kind=="shield":
                poly([(80,66),(107,78),(105,100),(95,115),(80,126),(65,115),(55,100),(53,78)],fg)
                poly([(80,75),(98,83),(96,99),(80,115),(64,99),(62,83)],ink)
        elif kind in {"left","right","up","down"}:
            angle={"right":0,"down":math.pi/2,"left":math.pi,"up":-math.pi/2}[kind]
            poly([(80+x*math.cos(angle)-y*math.sin(angle),80+x*math.sin(angle)+y*math.cos(angle)) for x,y in [(-15,-18),(17,0),(-15,18)]],fg)
        elif kind=="pause":
            poly([(62,56),(75,56),(75,104),(62,104)],fg);poly([(85,56),(98,56),(98,104),(85,104)],fg)
        elif kind in {"plus","minus"}:
            line([(53,80),(107,80)],fg,8)
            if kind=="plus":line([(80,53),(80,107)],fg,8)
        elif kind=="gear":
            poly([(80+(31 if i%3==0 else 25)*math.cos(math.pi*i/12),80+(31 if i%3==0 else 25)*math.sin(math.pi*i/12)) for i in range(24)],fg)
            ell((67,67,93,93),ink)
    return img.resize((160,160),Image.Resampling.LANCZOS)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--font",required=True);a=p.parse_args()
    out=ROOT/"skins"/"palettes";out.mkdir(parents=True,exist_ok=True)
    sheet=Image.new("RGB",(780,680),(31,37,42));d=ImageDraw.Draw(sheet)
    d.text((390,18),"ORIGINAL CONTROL THEMES",font=ImageFont.truetype(a.font,21),anchor="mt",fill="#f0e9df")
    for row,theme in enumerate(THEMES):
        folder=out/theme;folder.mkdir(exist_ok=True)
        for slot in SPEC:generate(slot,a.font,theme).save(folder/(slot+".png"),optimize=True)
        y=50+row*103
        d.text((14,y+47),theme.upper(),font=ImageFont.truetype(a.font,18),anchor="lm",fill="#e7e3db")
        for i,slot in enumerate(("STICK_KNOB","A","B","X","Y")):
            im=Image.open(folder/(slot+".png")).resize((95,95),Image.Resampling.LANCZOS)
            sheet.paste(im,(166+i*120,y),im)
    sheet.save(out/"palette-preview.png",optimize=True)
