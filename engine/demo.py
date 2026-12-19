"""Original deterministic artwork and sounds. No network, fonts or source files required."""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from engine.runtime import Tools, write_json

RATE = 48000
INK = "#231e36"
DARK = "#3c2741"
RUST = "#a94331"
ORANGE = "#ec652f"
GOLD = "#ffa63f"
SUN = "#ffda75"
CREAM = "#ffefce"
SHADE = "#d99069"
TEAL = "#077481"
AQUA = "#11c4be"
MINT = "#98f8da"


def fox(frame=0, cloak=AQUA):
    """72 px runner. Jitter is added after animation, deliberately independent of gait."""
    phase = frame * math.tau / 12
    swing = math.sin(phase)
    lift = round(2 * abs(math.cos(phase)))
    image = Image.new("RGBA", (76, 72))
    pen = ImageDraw.Draw(image)
    y = 1 - lift

    def poly(color, *points, dy=0):
        pen.polygon([(x, sy + y + dy) for x, sy in points], fill=color)

    def box(color, x, top, right, bottom):
        pen.rectangle((x, top+y, right, bottom+y), color)

    def stroke(color, a, b, w):
        pen.line([(a[0], a[1]+y), (b[0], b[1]+y)], color, width=w)

    # Tail with a cream tip and a swaying silhouette.
    d = round(3*math.cos(phase))
    poly(INK, (34,43),(26,38),(21,36+d),(13,35+d),(8,31+d),(4,25+d),(2,27+d),
         (2,38+d),(5,46+d),(12,52+d),(21,55+d),(31,54),(38,49))
    poly(RUST,(34,46),(25,40),(19,38+d),(10,37+d),(4,31+d),(5,41+d),
         (10,48+d),(18,52+d),(26,53),(32,51))
    poly(ORANGE,(31,44),(22,39+d),(15,37+d),(8,38+d),(10,44+d),(17,48+d),
         (25,49),(23,46),(30,48))
    poly(GOLD,(28,43),(21,39+d),(13,37+d),(16,41+d),(23,42+d))
    poly(SHADE,(4,31+d),(9,36+d),(15,37+d),(13,41+d),(16,43+d),(11,45+d),
         (15,50+d),(8,46+d),(5,41+d))
    poly(CREAM,(4,31+d),(9,35+d),(15,37+d),(12,39+d),(13,41+d),(9,41+d),
         (10,45+d),(6,42+d),(4,38+d))

    def leg(side, far):
        x = 40 + round(14*side)
        foot = 62 - y - round(5*max(-side,0)) - (2 if far and abs(side)<0.4 else 0)
        knee = (42 + round(8*side), 51 - round(4*max(side,0)))
        hip = (39, 44)
        end = (x, foot-4)
        for color, width in [(INK,11), (DARK if far else "#574165",7)]:
            stroke(color, hip, knee, width)
            stroke(color, knee, end, width)
        poly(INK,(x-5,foot-6),(x+2,foot-8),(x+5,foot-4),(x+8,foot-3),
             (x+8,foot+1),(x-5,foot+1))
        box("#623547" if far else "#95432e", x-3,foot-5,x+3,foot-1)
        box("#905235" if far else ORANGE,x-3,foot-5,x+2,foot-4)
        box("#bf6941" if far else GOLD,x+2,foot-3,x+5,foot-2)
        box("#614151", x-3,foot,x+6,foot)

    leg(-swing, True)
    # Far paw.
    far_x = 52+round(7*swing)
    stroke(INK,(43,35),(far_x,38),10)
    stroke("#435179",(43,35),(far_x,38),6)
    box(INK,far_x-3,32,far_x+5,39)
    box(RUST,far_x-2,34,far_x+3,37)
    box(GOLD,far_x+1,34,far_x+3,35)
    leg(swing,False)
    poly(INK,(34,30),(49,32),(51,42),(46,49),(31,48),(32,39))
    poly("#344263",(35,33),(46,33),(49,39),(45,46),(32,46))
    poly("#51658a",(41,33),(46,35),(46,42),(42,42))
    poly(CREAM,(45,33),(49,34),(47,40),(43,42))
    box(INK,32,42,46,45)
    box("#934334",33,43,45,44)
    box(GOLD,41,42,45,45)
    box("#6e3b32",42,43,44,44)
    # Trailing cloth, drawn in short bands so the flutter is visible on the timeline.
    for x in range(11,40):
        top = round(27+(39-x)/5 * math.sin(phase+(39-x)*0.25))
        if x < 17:
            top += 17-x
        bottom = top + (3 if x < 16 else 6)
        box(INK,x,top-2,x,bottom+2)
        box(TEAL,x,top,x,bottom)
        box(cloak,x,top,x,bottom-2)
        box(MINT,x,top,x,top)
    # Ears and head.
    poly(INK,(40,17),(53,5),(59,2),(60,4),(58,20),(56,24))
    poly(RUST,(47,15),(57,6),(55,19))
    poly("#653148",(50,15),(56,9),(55,17))
    poly(INK,(29,18),(28,9),(26,3),(27,1),(33,3),(43,12),(47,10),(46,13),
         (54,12),(59,17),(61,24),(67,24),(66,29),(60,34),(51,37),(40,37),
         (33,34),(25,32),(29,29),(24,27),(29,23),(27,18))
    poly(RUST,(31,20),(29,6),(34,8),(42,15),(52,14),(57,19),(59,26),(64,26),
         (58,31),(48,35),(40,35),(31,31),(33,28),(28,27),(33,24),(30,20))
    poly(ORANGE,(31,20),(30,7),(39,15),(51,14),(57,18),(59,25),(53,29),
         (40,32),(32,28),(36,24),(31,24),(35,21))
    poly(GOLD,(31,8),(39,15),(49,14),(55,16),(57,20),(49,19),(46,21),
         (42,19),(36,21),(38,18))
    poly("#582743",(31,8),(40,16),(33,19))
    poly("#ec8067",(33,12),(38,16),(34,17))
    poly(SUN,(43,15),(50,14),(54,16),(47,16),(45,17))
    poly(SHADE,(34,26),(40,26),(43,29),(52,29),(57,25),(64,26),(60,31),
         (53,35),(42,35),(36,32),(32,31),(37,30))
    poly(CREAM,(36,27),(42,27),(45,29),(52,28),(56,25),(63,25),(63,28),
         (58,32),(48,34),(42,33),(38,31),(41,31))
    box(INK,60,24,65,26)
    box(INK,61,26,63,27)
    box("#676083",61,24,63,24)
    box(RUST,45,22,50,27)
    box(INK,46,21,50,27)
    box(INK,44,20,48,21)
    box("#13132c",48,23,50,26)
    box(AQUA,47,25,48,26)
    box("#ffffff",47,22,48,23)
    box(ORANGE,41,26,43,27)
    box(INK,56,29,59,29)
    # Scarf and clasp.
    poly(INK,(32,30),(42,34),(52,34),(51,39),(44,41),(32,37))
    poly(TEAL,(34,32),(43,35),(50,35),(48,38),(42,39),(34,36))
    poly(cloak,(34,32),(43,35),(50,35),(44,37),(35,35))
    box(GOLD,44,36,47,39)
    box(CREAM,45,36,46,37)
    # Near arm.
    elbow = (32-round(5*swing), 42)
    paw_x = 34-round(11*swing)
    paw_y = 42-round(4*abs(swing))
    for color, width in [(INK,11),("#47547b",7)]:
        stroke(color,(37,36),elbow,width)
        stroke(color,elbow,(paw_x,paw_y),width)
    box(INK,paw_x-4,paw_y-4,paw_x+4,paw_y+4)
    box(RUST,paw_x-3,paw_y-3,paw_x+3,paw_y+2)
    box(ORANGE,paw_x-3,paw_y-3,paw_x+2,paw_y)
    box(GOLD,paw_x-2,paw_y-3,paw_x+1,paw_y-2)
    box("#fda958",35,34,37,35)
    return image


def crystal(frame, hue=0):
    colors = [
        ("#432477","#773dd1","#bc74fa","#ffd4ff"),
        ("#0a475c","#0882a7","#46dedd","#c8fff5"),
        ("#7e1745","#da2856","#ff806b","#fff1ad"),
    ][hue]
    tile = Image.new("RGBA",(64,64))
    p = ImageDraw.Draw(tile)
    y = round(3*math.sin(frame*math.tau/8))
    def facet(c, *points):
        p.polygon([(x, yy+y) for x,yy in points], fill=c)
    facet(INK,(14,24),(24,10),(40,10),(50,24),(32,55))
    facet(colors[0],(17,24),(25,13),(39,13),(47,24),(32,51))
    facet(colors[1],(17,24),(25,13),(29,24),(32,50))
    facet(colors[2],(17,24),(25,13),(39,13),(47,24))
    facet(colors[3],(20,23),(26,14),(38,14),(29,16),(26,23))
    facet(colors[1],(37,23),(38,14),(46,23))
    facet(colors[2],(26,25),(38,25),(32,50))
    facet(colors[3],(27,25),(30,25),(31,38))
    for n in range(6):
        angle = math.tau*(n/6+frame/48)
        x = round(32+25*math.cos(angle))
        ty = round(31+23*math.sin(angle))
        radius = 1+(frame+n)%3
        p.line((x-radius,ty,x+radius,ty),colors[2])
        p.line((x,ty-radius,x,ty+radius),colors[3])
        p.point((x,ty),"white")
    return tile


def ground():
    rng = np.random.default_rng(205)
    size = 192
    yy,xx = np.mgrid[:size,:size]
    noise = rng.normal(0,3.5,(size,size))
    tone = (0.21*xx+0.16*yy+noise)[:,:,None]
    rgb = np.clip(np.array([23,56,67])+tone,0,255).astype("uint8")
    image = Image.fromarray(rgb)
    p = ImageDraw.Draw(image)
    for row in range(-1,7):
        for col in range(-1,6):
            x = col*49 + (row%2)*24 + int(rng.integers(-3,3))
            y = row*34 + int(rng.integers(-2,2))
            shade = int(0.19*x+0.14*y+rng.integers(-9,10))
            def tint(r,g,b):
                return tuple(max(0,v+shade) for v in (r,g,b))
            def stone(dy, color):
                points = [(1,8),(7,2),(37,1),(47,7),(46,25),(40,29),(8,29),(1,23)]
                p.polygon([(x+a,y+b+dy) for a,b in points],color)
            stone(3,tint(10,22,36))
            stone(1,tint(37,57,73))
            stone(0,tint(117,148,147))
            stone(2,tint(62,90,105))
            for _ in range(42):
                px,py = x+int(rng.integers(6,42)), y+int(rng.integers(7,27))
                p.line((px,py,px+int(rng.integers(1,4)),py),tint(77,104,116))
            for _ in range(int(rng.integers(3,18))):
                px,py = x+int(rng.integers(-3,19)),y+int(rng.integers(-4,6))
                p.rectangle((px,py,px+3,py+2),tint(31,89,74))
                p.line((px,py,px+2,py),tint(101,150,71))
    return image.convert("RGBA")


def panel():
    image = Image.new("RGBA",(96,64))
    p = ImageDraw.Draw(image)
    for inset, fill in [(0,INK),(2,"#915338"),(3,"#ffe599"),(5,"#a6633b"),(7,"#14152b"),(9,"#304068")]:
        p.rounded_rectangle((inset,inset,95-inset,63-inset),max(0,10-inset),fill)
    for x in (8,87):
        for y in (8,55):
            for r,c in [(7,INK),(6,GOLD),(4,TEAL),(2,MINT)]:
                p.polygon([(x-r,y),(x,y-r),(x+r,y),(x,y+r)],c)
    return image


def wav(path: Path, samples: np.ndarray):
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1 if samples.ndim == 1 else samples.shape[1])
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        stream.writeframes(np.rint(np.clip(samples,-1,1)*32767).astype("<i2").tobytes())


def sounds(dest: Path):
    t = np.arange(RATE)/RATE
    tone = np.sin(math.tau*(660*t+340*t*t))*np.exp(-6*t)
    tone += 0.45*np.sin(math.tau*1320*t)*np.exp(-9*t)
    for i,n in enumerate([988,1320,1661]):
        z = np.maximum(0,t-0.08*(i+1))
        tone += 0.5*np.sin(math.tau*n*z)*np.exp(-9*z)
    wav(dest/"Star Pickup.wav", np.pad(0.32*tone,(RATE*18//100,0)))
    rng = np.random.default_rng(130)
    impact = np.sin(math.tau*(170*t+8*(1-np.exp(-45*t)))) + 0.45*rng.standard_normal(len(t))
    wav(dest/"Stone Hit.wav", np.pad(0.44*impact*np.exp(-17*t),(RATE//10,0)))
    t = np.arange(RATE*9)/RATE
    pad = np.zeros_like(t)
    for i,n in enumerate((146.83,220,293.66,349.23,440,523.25)):
        pad += 0.036*np.sin(math.tau*n*t + 0.8*np.sin(1.5*t+i))
    for i,n in enumerate([587,880,698,660,523,440,349,440,587,880,1046,880,784,660,440,523]):
        z = np.maximum(0,t-i*0.525)
        pad += 0.16*np.sin(math.tau*n*z)*(1-np.exp(-60*z))*np.exp(-3.5*z)
    wav(dest/"Lantern Grove.wav", np.stack((pad,0.87*pad+0.13*np.roll(pad,740)),axis=1))


def generate(dest: Path, tools: Tools, *, starter=False):
    dest.mkdir(exist_ok=True, parents=True)
    for folder in ["Ember Run", "Prism", "Roster", "Jewels"]:
        (dest/folder).mkdir(exist_ok=True)
    frames = []
    for i in range(12):
        tools.check()
        sprite = fox(i)
        img = Image.new("RGBA",(84,76))
        img.alpha_composite(sprite,(4+[0,2,-1,3,-2][i%5],2+[0,2,-2,1][i%4]))
        img = img.resize((252,228),Image.Resampling.NEAREST)
        img.save(dest/"Ember Run"/f"ember_{i+1:02}.png")
        plate = Image.new("RGB",img.size, "#23cd77")
        plate.paste(img,mask=img.getchannel("A"))
        frames.append(plate.tobytes())
    tools.run(["-f","rawvideo","-pix_fmt","rgb24","-s","252x228","-r",12,"-i","pipe:0",
               "-an","-c:v","libx264","-threads",2,"-crf",13,"-pix_fmt","yuv420p",dest/"Green Sprint.mp4"],
              data=b"".join(frames))
    for i in range(8):
        crystal(i).resize((192,192),Image.Resampling.NEAREST).save(dest/"Prism"/f"prism_{i+1:02}.png")
    for i,c in enumerate((AQUA, "#fb4e74","#9665f5")):
        img = fox(1+i*2,c).resize((380,360),Image.Resampling.NEAREST)
        canvas = Image.new("RGBA",(480,480))
        canvas.alpha_composite(img,(i*39,105-i*43))
        canvas.save(dest/"Roster"/f"hero_{i+1}.png")
        jewel = Image.new("RGBA",(144,144))
        jewel.alpha_composite(crystal(i,i).resize((128,128),Image.Resampling.NEAREST),(i*8,16-i*8))
        jewel.save(dest/"Jewels"/f"gem_{i+1}.png")
    ground().save(dest/"Moss Stone.png")
    panel().save(dest/"Gilded Panel.png")
    sounds(dest)
    if starter:
        # Only the immutable, bundled starter set can reuse its build-time media data.
        catalog = {}
        for module, name, paths, _ in samples(dest):
            if paths[0].suffix == ".mp4":
                catalog[name] = tools.inspect(paths[0],"v")
                tools.run(["-i",paths[0],"-frames:v",1,"-vf","scale=128:-1",
                           "-threads",1,dest/(name+".thumb.png")])
            elif module=="audio":
                catalog[name] = tools.inspect(paths[0],"a")
        write_json(dest/"catalog.json",catalog)


def samples(dest: Path):
    def group(name):
        return sorted((dest/name).glob("*.png"))
    return [
        ("sprite", "Ember Run", group("Ember Run"), {"pixel":3}),
        ("sprite", "Prism", group("Prism"), {"pixel":3, "align":"none", "fps":8}),
        ("sprite", "Green Sprint.mp4", [dest/"Green Sprint.mp4"],
         {"key":True, "color":"#23cd77", "pixel":3, "tolerance":43, "softness":65}),
        ("art", "Moss Stone.png", [dest/"Moss Stone.png"], {"mode":"tile"}),
        ("art", "Roster", group("Roster"), {"mode":"portrait"}),
        ("art", "Jewels", group("Jewels"), {"mode":"icon"}),
        ("art", "Gilded Panel.png", [dest/"Gilded Panel.png"],
         {"mode":"slice","left":16,"right":16,"top":16,"bottom":16}),
        ("audio", "Star Pickup.wav", [dest/"Star Pickup.wav"], {"mode":"sfx"}),
        ("audio", "Stone Hit.wav", [dest/"Stone Hit.wav"], {"mode":"sfx"}),
        ("audio", "Lantern Grove.wav", [dest/"Lantern Grove.wav"], {"mode":"bgm"}),
    ]
