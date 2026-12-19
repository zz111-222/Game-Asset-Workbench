from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from engine.images import open_image
from engine.runtime import Problem, Tools, clean_name, write_json
from engine.settings import Art


def match_edges(array: np.ndarray):
    for axis in (0,1):
        view = np.swapaxes(array,axis,0)
        edge = (view[0].astype(np.float32)+view[-1])*0.5
        view[0] = view[-1] = np.rint(edge).astype(np.uint8)


def seamless(image: Image.Image, percent: int) -> Image.Image:
    if not percent:
        return image.copy()
    if min(image.size) < 4:
        raise Problem("平铺贴图的宽高须至少 4 像素", "A tile must be at least 4 pixels on each side.")
    data = np.asarray(image.convert("RGBa")).copy()
    # Move the discontinuity to the interior and feather across it using unshifted samples.
    # The second axis acts on the result of the first, so the four corners also agree.
    for axis in (0,1):
        original = np.moveaxis(data,axis,0)
        n = len(original)
        half = n//2
        span = min(half,max(2,round(n*percent/100)))
        offset = np.roll(original,half,axis=0)
        for i in range(half-span,half+span):
            t = max(0,(abs(i-half+0.5)-0.5)/(span-1))
            weight = t*t*(3-2*t)
            offset[i] = np.rint(original[i]*(1-weight)+offset[i]*weight).astype(np.uint8)
        data = np.moveaxis(offset,0,axis)
    match_edges(data)
    return Image.fromarray(data,"RGBa").convert("RGBA")


def maps(image: Image.Image, options: Art):
    gray = cv2.cvtColor(np.asarray(image),cv2.COLOR_RGBA2GRAY)
    height = cv2.GaussianBlur(np.pad(gray,1,mode="wrap"),(3,3),0)[1:-1,1:-1].copy()
    if options.blend:
        match_edges(height)
    # Periodic differences prevent dark rims in a repeated material.
    normals = np.empty((*height.shape,3),np.uint8)
    for start in range(0,len(height),256):
        rows = np.arange(start,min(start+256,len(height)))
        stripe = height[rows].astype(np.float32)
        dx = np.roll(stripe,-1,1)-np.roll(stripe,1,1)
        dy = height[(rows+1)%len(height)].astype(np.float32)-height[rows-1]
        dx *= -options.strength/510
        dy *= (-1 if options.invert_y else 1)*options.strength/510
        z = 1/np.sqrt(dx*dx+dy*dy+1)
        normal = np.stack((dx*z,dy*z,z),axis=2)
        normals[rows] = np.rint((normal+1)*127.5).astype(np.uint8)
    if options.blend:
        match_edges(normals)
    return Image.fromarray(height),Image.fromarray(normals)


def bounds(image: Image.Image):
    box = image.getbbox()
    if not box:
        raise Problem("素材完全透明，无法确定边界", "Cannot align an entirely transparent image.")
    return image.crop(box)


def portrait(image: Image.Image, opts: Art):
    src = bounds(image)
    w,h = opts.width,opts.height
    cx = round(w*opts.center/100)
    line = round(h*opts.guide/100)
    available_h = {"feet":line,"middle":2*min(line,h-line),"top":h-line}[opts.reference]
    if available_h < 1:
        raise Problem("参考线外没有可用空间，请调整参考线", "Move the guide to leave room for the subject.")
    factor = min(2*min(cx,w-cx)/src.width,available_h/src.height)
    sw,sh = max(1,round(src.width*factor)),max(1,round(src.height*factor))
    top = line-{"feet":sh,"middle":sh//2,"top":0}[opts.reference]
    result = Image.new("RGBA",(w,h))
    result.paste(src.resize((sw,sh),Image.Resampling.LANCZOS),(cx-sw//2,top))
    return result, {"center":cx,"guide":line,"reference":opts.reference}


def icon(image: Image.Image, opts: Art):
    src = bounds(image)
    pad = round(opts.size*opts.margin/100)
    side = max(1,opts.size-2*pad)
    ratio = side/max(src.size)
    sw,sh = max(1,round(src.width*ratio)),max(1,round(src.height*ratio))
    result = Image.new("RGBA",(opts.size,opts.size))
    result.paste(src.resize((sw,sh),Image.Resampling.LANCZOS),((opts.size-sw)//2,(opts.size-sh)//2))
    return result, {"inset":pad}


def nine_slice(src: Image.Image, opts: Art):
    w,h = opts.stretch_w,opts.stretch_h
    left,top,right,bottom = opts.left,opts.top,opts.right,opts.bottom
    if left+right >= min(w,src.width) or top+bottom >= min(h,src.height):
        raise Problem("边框总宽或总高必须小于原图和目标图尺寸",
                      "Borders must leave a center area in both the source and the target.")
    sx = (0,left,src.width-right,src.width)
    sy = (0,top,src.height-bottom,src.height)
    tx = (0,left,w-right,w)
    ty = (0,top,h-bottom,h)
    result = Image.new("RGBA",(w,h))
    for row in range(3):
        for column in range(3):
            size = tx[column+1]-tx[column],ty[row+1]-ty[row]
            if min(size) == 0:
                continue
            patch = src.crop((sx[column],sy[row],sx[column+1],sy[row+1]))
            result.paste(patch.resize(size,Image.Resampling.NEAREST),(tx[column],ty[row]))
    return result, {"borders":[left,top,right,bottom],"sourceSize":list(src.size)}


def process(src: Image.Image, opts: Art):
    match opts.mode:
        case "tile":
            result = seamless(src,opts.blend)
            height,normal = maps(result,opts)
            return {"tile":result,"height":height,"normal":normal,"original":src},{}
        case "portrait":
            result,meta = portrait(src,opts)
        case "icon":
            result,meta = icon(src,opts)
        case "slice":
            result,meta = nine_slice(src,opts)
            return {"slice":result,"source":src},meta
    return {opts.mode:result},meta


def render(paths: list[Path], opts: Art, out: Path, tools: Tools, index: int | None = None):
    if index is not None and index >= len(paths):
        raise Problem("当前图片不存在", "Image index is outside the batch.")
    items = []
    for i,path in enumerate(paths):
        if index is not None and i != index:
            continue
        tools.check()
        images,meta = process(open_image(path),opts)
        name = f"{i+1:03}_{clean_name(path.stem)}"
        target = out if index is not None or len(paths) == 1 else out/name
        target.mkdir(exist_ok=True)
        files = {}
        w,h = images[opts.mode].size
        for channel,image in images.items():
            if channel == "original" and index is None:
                continue
            tools.check()
            files[channel] = channel+".png"
            if index is not None and max(image.size)>1600:
                image.thumbnail((1600,1600),Image.Resampling.LANCZOS)
            image.save(target/files[channel],compress_level=3)
        entry = dict(source=path.name,width=w,height=h,files=files,**meta)
        if target != out:
            entry["directory"] = name
        items.append(entry)
        del images
    if index is not None:
        return items[0]
    write_json(out/"art.json",{"settings":opts.model_dump(),"items":items})
    return {"count":len(items)}
