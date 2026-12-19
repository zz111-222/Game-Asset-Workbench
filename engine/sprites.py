from __future__ import annotations

import math
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image, ImageColor

from engine.images import VIDEOS, open_image
from engine.runtime import Problem, Tools, write_json
from engine.settings import Sprite

MAX_FRAME_PIXELS = 42_000_000
MAX_ATLAS_PIXELS = 64_000_000


def matte(image: Image.Image, opts: Sprite) -> Image.Image:
    if not opts.key:
        return image
    bg = np.array(ImageColor.getrgb(opts.color), np.float32)
    raw = np.asarray(image).copy()
    # Work in strips with a halo for the neighborhood filter. This also bounds memory on 4K images.
    for y in range(0, image.height, 256):
        lo, hi = max(0, y-4), min(y+260, image.height)
        rgba = np.asarray(image.crop((0, lo, image.width, hi)))
        rgb = rgba[..., :3].astype(np.float32)
        diff = rgb - bg
        dist = np.sqrt(np.einsum("ijk,ijk->ij", diff, diff))
        if opts.softness:
            alpha = np.clip((dist-opts.tolerance)/opts.softness, 0, 1)
        else:
            alpha = (dist > opts.tolerance).astype(np.float32)
        if opts.despill:
            # Estimate local foreground from opaque neighbors, then solve C = a*F + (1-a)*B.
            opaque = ((alpha >= 0.999) & (rgba[...,3] > 200)).astype(np.float32)
            # An edge mixed with a bright key may already exceed the color tolerance.
            # Use only the interior of the opaque mask to estimate foreground color.
            kernel = np.ones((3,3),np.uint8)
            opaque = cv2.erode(opaque,kernel)
            weight = cv2.blur(opaque,(7,7))
            neighbor = cv2.blur(rgb*opaque[...,None],(7,7))/np.maximum(weight[...,None],1e-5)
            axis = neighbor - bg
            length2 = np.einsum("ijk,ijk->ij",axis,axis)
            amount = np.einsum("ijk,ijk->ij",diff,axis)/np.maximum(length2,1)
            border = cv2.dilate((alpha < 0.99).astype(np.uint8),kernel)
            usable = (weight > 0) & (length2 > 64) & (border > 0) & (alpha > 0)
            usable &= (amount > 0.02) & (amount < 0.99)
            residual = diff - amount[...,None]*axis
            usable &= np.einsum("ijk,ijk->ij",residual,residual) < 38**2
            opacity = np.where(usable, np.minimum(alpha,amount), alpha)
            blend = opts.despill / 100
            rgb += blend * (bg + diff/np.maximum(opacity[...,None],0.05) - rgb)
            alpha += blend * (opacity - alpha)
        out = raw[y:y+256]
        local = slice(y-lo,y-lo+len(out))
        out[...,3] = np.rint(rgba[local,:,3]*alpha[local]).astype(np.uint8)
        out[...,:3] = np.clip(np.rint(rgb[local]),0,255).astype(np.uint8)
        out[out[...,3] == 0,:3] = 0
    return Image.fromarray(raw)


def pixel_snap(image: Image.Image, size: int) -> Image.Image:
    if size == 1:
        return image
    w,h = (max(1,round(v/size)) for v in image.size)
    # A real lower-resolution sample grid. Premultiply so transparent RGB cannot bleed.
    small = cv2.resize(np.asarray(image.convert("RGBa")), (w,h), interpolation=cv2.INTER_AREA)
    restored = np.asarray(Image.fromarray(small, "RGBa").convert("RGBA")).copy()
    restored[restored[...,3] < 128] = 0
    restored[restored[...,3] >= 128,3] = 255
    return Image.fromarray(restored)


def anchor(image: Image.Image, mode: str):
    if mode == "none":
        return image.width//2, image.height//2
    alpha = np.asarray(image.getchannel("A"))
    mask = (alpha >= 24).astype(np.uint8)
    if not mask.any():
        return None
    # Disregard isolated flecks when finding the floor; retain the original artwork.
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if count > 2:
        keep = stats[:,cv2.CC_STAT_AREA] >= max(2, stats[1:,cv2.CC_STAT_AREA].max()*0.005)
        keep[0] = False
        if keep.any():
            mask = keep[labels].astype(np.uint8)
    if mode == "feet":
        x, y, width, height = cv2.boundingRect(mask)
        return x+width//2, y+height
    m = cv2.moments(mask*alpha)
    return round(m["m10"]/m["m00"]), round(m["m01"]/m["m00"])


def align_frames(frames: list[Image.Image], mode: str):
    boxes = [im.getbbox() for im in frames]
    if not any(boxes):
        raise Problem("所有帧均为透明，请调整抠色参数", "Every frame is transparent. Adjust the key settings.")
    points = [anchor(im,mode) or (im.width//2, im.height//2) for im in frames]
    dimensions, pivot = [], []
    for axis in (0,1):
        before = max((p[axis]-b[axis] for b,p in zip(boxes,points) if b),default=0)
        after = max((b[axis+2]-p[axis] for b,p in zip(boxes,points) if b),default=0)
        original = max(im.size[axis] for im in frames)
        size = max(original,before+after)
        target = round(float(np.median([p[axis] for b,p in zip(boxes,points) if b])))
        dimensions.append(size)
        pivot.append(max(before,min(target,size-after)))
    if math.prod(dimensions)*len(frames) > MAX_FRAME_PIXELS:
        raise Problem("对齐画布过大，请减少帧数或缩小尺寸", "Aligned frames are too large. Reduce frame count or dimensions.")
    result = []
    for frame,box,point in zip(frames,boxes,points):
        canvas = Image.new("RGBA",tuple(dimensions))
        if box:
            canvas.paste(frame.crop(box),(pivot[0]+box[0]-point[0],pivot[1]+box[1]-point[1]))
        result.append(canvas)
    return result, pivot


def extract(path: Path, dest: Path, opts: Sprite, tools: Tools):
    info = tools.inspect(path,"v")
    if info["duration"] and opts.start >= info["duration"]:
        raise Problem("起始时间超出视频时长", "Start time is outside the video.")
    pixels = info["width"] * info["height"]
    count = min(opts.limit, max(1, math.ceil((info["duration"]-opts.start)*opts.fps))) if info["duration"] else opts.limit
    if pixels > 16_777_216 or pixels*count > 200_000_000:
        raise Problem("抽帧量过大，请降低帧率或帧数上限", "Reduce the extraction frame rate or frame limit.")
    tools.run(["-protocol_whitelist","file,pipe","-ss",opts.start,"-i",path,"-map","0:v:0","-an",
               "-vf",f"fps={opts.fps}:round=up","-frames:v",opts.limit,"-threads",2,
               "-pix_fmt","rgba",dest/"frame_%05d.png"])
    frames = sorted(dest.glob("frame_*.png"))
    if not frames:
        raise Problem("没有抽取到帧，请调整时间", "No frames extracted. Adjust the start time.")
    return frames


def render(paths: list[Path], opts: Sprite, work: Path, tools: Tools):
    frames = []
    total = 0
    with TemporaryDirectory(dir=work) as tmp:
        if paths[0].suffix.lower() in VIDEOS:
            paths = extract(paths[0],Path(tmp),opts,tools)
        for path in paths[:opts.limit]:
            tools.check()
            image = open_image(path)
            total += max(1,round(image.width/opts.pixel))*max(1,round(image.height/opts.pixel))
            if total > MAX_FRAME_PIXELS:
                raise Problem("帧总像素超限，请减少帧数或提高像素倍率", "Reduce frame count or increase Pixel Snap.")
            frames.append(pixel_snap(matte(image,opts),opts.pixel))
    return align_frames(frames,opts.align)


def layout(count: int, opts: Sprite):
    if opts.character:
        if count != 12:
            raise Problem("单角色行走图需要正好 12 帧，按下、左、右、上各 3 帧排列",
                          "A character sheet requires 12 frames in down, left, right, up order, three each.")
        return 3,4,0
    cols = min(count,opts.columns)
    return cols,math.ceil(count/cols),opts.padding


def atlas(frames, pivot, opts: Sprite, dest: Path, preview=False):
    w,h = frames[0].size
    cols,rows,pad = layout(len(frames),opts)
    width,height = cols*(w+2*pad),rows*(h+2*pad)
    if max(width,height) > 16384 or width*height > MAX_ATLAS_PIXELS:
        raise Problem("图集过大，请调整列数、帧数或像素倍率", "Atlas exceeds limits. Adjust columns, frame count or Pixel Snap.")
    scale = min(1, 4096/max(width,height), 512/max(w,h)) if preview else 1
    pw,ph = max(1,round(w*scale)),max(1,round(h*scale))
    gap = 0 if preview else pad
    sheet = Image.new("RGBA",(cols*(pw+2*gap),rows*(ph+2*gap)))
    regions = []
    for i,image in enumerate(frames):
        x,y = i%cols*(w+2*pad)+pad,i//cols*(h+2*pad)+pad
        if preview:
            sheet.paste(image.resize((pw,ph),Image.Resampling.NEAREST),(i%cols*pw,i//cols*ph))
        else:
            sheet.paste(image,(x,y))
        regions.append([x,y,w,h])
    filename = "$Character.png" if opts.character else "sheet.png"
    sheet.save(dest/filename,compress_level=3)
    meta = dict(image=filename, width=width, height=height, count=len(frames), frameWidth=w,
                frameHeight=h, columns=cols, rows=rows, padding=pad, fps=opts.fps, pivot=pivot)
    if preview:
        return dict(**meta, previewWidth=pw, previewHeight=ph)
    for target in set(opts.targets):
        common = dict(meta,engine=target, schema="gaw/1")
        if target == "unity":
            common.update(origin="bottom-left",pivot=[pivot[0]/w,1-pivot[1]/h])
            entries = [dict(name=f"frame_{i:03d}",rect=dict(x=x,y=height-y-h,width=w,height=h),
                            pivot=dict(x=common["pivot"][0],y=common["pivot"][1]),alignment=9)
                       for i,(x,y,_,_) in enumerate(regions)]
        elif target == "godot":
            common.update(origin="top-left",animation="default",loop=True)
            entries = [dict(region=region, duration=1.0, offset=[-pivot[0],-pivot[1]]) for region in regions]
        else:
            common.update(origin="top-left", singleCharacter=opts.character, patternCount=3 if opts.character else cols)
            entries = [dict(index=i,sx=r[0],sy=r[1],sw=w,sh=h,pattern=i%cols,
                            direction=(2,4,6,8)[i//3] if opts.character else None)
                       for i,r in enumerate(regions)]
        write_json(dest/(target+".json"),dict(common,frames=entries))
    return meta
