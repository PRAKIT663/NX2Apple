#!/usr/bin/env python3
"""Original low-glare orange/navy touch overlay. No imported game artwork."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import argparse, math
from generate_muted_controls import SPEC as ORIGINAL
ROOT = Path(__file__).resolve().parent
ORANGE = (193, 114, 61, 255)
BLUE = (89, 135, 181, 255)
CYAN = (156, 219, 225, 255)
IVORY = (239, 235, 221, 255)
DARK = (24, 30, 37, 158)
SPEC = dict(ORIGINAL)
SPEC.update({"A": ("fist", ORANGE), "B": ("step", BLUE),
             "X": ("energy", BLUE), "Y": ("shield", BLUE)})

def render(name, font):
    kind = SPEC[name][0]
    s = 4
    im = Image.new("RGBA", (160*s, 160*s))
    d = ImageDraw.Draw(im)
    accent = ORANGE if name in {"A","L","ZL","LS","DLEFT","DUP","DRIGHT","DDOWN","GEAR","PAUSE","MINUS","PLUS","STICK_RING","STICK_KNOB"} else BLUE
    def xy(p): return tuple(round(v*s) for v in p)
    def ell(b, fill=None, outline=None, width=1): d.ellipse(xy(b), fill=fill, outline=outline, width=width*s)
    def poly(p,fill=IVORY): d.polygon([xy(q) for q in p], fill=fill)
    def line(p,fill=IVORY,width=6): d.line([xy(q) for q in p],fill=fill,width=width*s,joint="curve")
    def arc(b,a,z,fill=IVORY,width=4): d.arc(xy(b),a,z,fill=fill,width=width*s)
    def label(text,y,size): d.text((80*s,y*s),text,font=ImageFont.truetype(font,size*s),anchor="mm",fill=IVORY,stroke_width=0)
    if kind=="ring":
        ell((8,8,152,152),(24,30,37,76),ORANGE,2)
        ell((51,51,109,109),None,(239,235,221,110),2)
    elif kind=="knob":
        ell((27,27,133,133),(169,93,44,214),ORANGE,3)
        ell((32,32,128,128),None,(223,166,117,135),2)
    else:
        ell((7,7,153,153),DARK,(15,19,25,215),3)
        ell((10,10,150,150),None,accent,3)
        ell((15,15,145,145),None,(255,255,255,32),1)
        if name in {"L","R","ZL","ZR","LS","RS"}:
            label(name,80,37)
        elif name in {"A","B","X","Y"}:
            label(name,43,30)
            if kind=="fist":
                # A compact, original stylized hand silhouette, not brand artwork.
                poly([(45,106),(52,88),(62,81),(64,69),(76,67),(85,70),(91,66),(104,73),(113,84),(111,100),(101,111),(88,116),(74,129)])
                line([(62,81),(74,93),(85,90),(90,81),(103,91)],(24,30,37,255),3)
                line([(70,112),(81,117)],(24,30,37,255),3)
            elif kind=="step":
                line([(49,94),(80,69),(111,94)],IVORY,8)
                line([(49,119),(80,94),(111,119)],IVORY,8)
            elif kind=="energy":
                ell((61,76,99,114),CYAN)
                arc((48,63,112,127),207,335,CYAN,5)
                arc((48,63,112,127),27,155,CYAN,5)
            elif kind=="shield":
                poly([(80,66),(107,78),(105,100),(95,115),(80,126),(65,115),(55,100),(53,78)])
                poly([(80,75),(98,83),(96,99),(80,115),(64,99),(62,83)],(35,43,52,255))
        elif kind in {"left","right","up","down"}:
            angle={"right":0,"down":math.pi/2,"left":math.pi,"up":-math.pi/2}[kind]
            poly([(80+x*math.cos(angle)-y*math.sin(angle),80+x*math.sin(angle)+y*math.cos(angle)) for x,y in [(-15,-18),(17,0),(-15,18)]])
        elif kind=="pause":
            poly([(62,56),(75,56),(75,104),(62,104)])
            poly([(85,56),(98,56),(98,104),(85,104)])
        elif kind in {"plus","minus"}:
            line([(53,80),(107,80)],IVORY,8)
            if kind=="plus": line([(80,53),(80,107)],IVORY,8)
        elif kind=="gear":
            poly([(80+(31 if i%3==0 else 25)*math.cos(math.pi*i/12),80+(31 if i%3==0 else 25)*math.sin(math.pi*i/12)) for i in range(24)])
            ell((67,67,93,93),(35,43,52,255))
    return im.resize((160,160),Image.Resampling.LANCZOS)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--font",required=True);a=p.parse_args()
    out=ROOT/"skins"/"ember-energy";out.mkdir(parents=True,exist_ok=True)
    sheet=Image.new("RGB",(960,820),(43,53,62));d=ImageDraw.Draw(sheet)
    d.text((480,25),"EMBER ENERGY · ORIGINAL TOUCH SKIN",font=ImageFont.truetype(a.font,25),anchor="mt",fill=IVORY[:3])
    for i,name in enumerate(SPEC):
        img=render(name,a.font);img.save(out/(name+".png"),optimize=True)
        x=16+i%5*190;y=62+i//5*184
        sheet.paste(img,(x,y),img)
        d.text((x+80,y+159),name,font=ImageFont.truetype(a.font,14),anchor="mt",fill=IVORY[:3])
    sheet.save(ROOT/"skins"/"ember-energy-preview.png",optimize=True)
