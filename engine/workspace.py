from __future__ import annotations

import io
import json
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from engine import art, audio, demo, sprites
from engine.images import AUDIO, IMAGES, VIDEOS, natural_key, open_image, thumb
from engine.runtime import ROOT, RESOURCES, VERSION, Problem, Tools, publication, write_json
from engine.settings import Art, Audio, Operation, Sprite

MODELS = {"sprite":Sprite, "art":Art, "audio":Audio}
TYPES = {"sprite":IMAGES | VIDEOS, "art":IMAGES, "audio":AUDIO}


@dataclass
class Asset:
    id: str
    module: str
    name: str
    paths: list[Path]
    defaults: dict
    data: dict
    sample: bool

    def public(self):
        return dict(id=self.id, module=self.module, name=self.name, count=len(self.paths),
                    options=self.defaults, sample=self.sample, **self.data)


class Workspace:
    def __init__(self, root=ROOT, tools=None):
        self.root = root
        self.tools = tools or Tools()
        self.session = root/"Workspace"/("session-"+uuid.uuid4().hex[:12])
        self.session.mkdir(parents=True)
        self.prefs = self.session.parent/"preferences.json"
        self.output = root/"Exports"
        self.language = "zh"
        self.assets: dict[str,Asset] = {}
        self.lock = threading.RLock()
        self.recent: list[Path] = []
        self.samples_loaded = False
        if self.prefs.is_file():
            try:
                prefs = json.loads(self.prefs.read_text(encoding="utf-8"))
                if prefs.get("language") in ("zh","en"):
                    self.language = prefs["language"]
                output = Path(prefs.get("output",""))
                if output.is_absolute() and output.is_dir():
                    self.output = output
            except (OSError,ValueError,TypeError,AttributeError):
                pass

    def preferences(self, *, language=None, output=None):
        with self.lock:
            language = language or self.language
            output = output or self.output
            temp = self.session/"preferences.tmp"
            write_json(temp,dict(language=language,output=str(output) if output!=self.root/"Exports" else ""))
            temp.replace(self.prefs)
            self.language, self.output = language,output
            return {"language":language,"output":str(output)}

    def close(self):
        self.tools.stop()
        if self.lock.acquire(timeout=0.35):
            try:
                shutil.rmtree(self.session,ignore_errors=True)
            finally:
                self.lock.release()

    def _asset(self, module, name, paths, overrides=None, sample=False, cached=None):
        self.tools.check()
        if not paths or any(not p.is_file() or p.suffix.lower() not in TYPES[module] for p in paths):
            raise Problem("找不到支持的本地素材", "No supported local asset found.")
        uid = uuid.uuid4().hex[:12]
        options = MODELS[module](**(overrides or {})).model_dump()
        first = paths[0]
        data = {}
        if first.suffix.lower() in AUDIO:
            media = cached or self.tools.inspect(first,"a")
            data.update(kind="audio",duration=media["duration"],channels=media["channels"])
            if not overrides and media["duration"] > 12:
                options["mode"] = "bgm"
        else:
            folder = self.session/uid
            folder.mkdir()
            if first.suffix.lower() in VIDEOS:
                media = cached or self.tools.inspect(first,"v")
                poster = first.with_name(name+".thumb.png")
                if cached and poster.is_file():
                    shutil.copyfile(poster,folder/"thumb.png")
                else:
                    self.tools.run(["-protocol_whitelist","file,pipe","-i",first,"-an","-frames:v",1,
                                    "-vf","scale=128:128:force_original_aspect_ratio=decrease",
                                    "-threads",1,folder/"thumb.png"])
                data.update(kind="video",duration=media["duration"],width=media["width"],height=media["height"])
                pixels = max(1,media["width"]*media["height"])
                options["limit"] = max(1,min(options["limit"],sprites.MAX_FRAME_PIXELS//pixels))
                options["columns"] = max(1,min(options["columns"],16384//(media["width"]+4)))
            else:
                image = open_image(first)
                data.update(kind="sequence" if len(paths)>1 else "image",width=image.width,height=image.height)
                if module == "sprite":
                    options["limit"] = len(paths)
                if module == "art" and not overrides:
                    for key, dim in [("left",image.width),("right",image.width),("top",image.height),("bottom",image.height)]:
                        options[key] = min(12,dim//4)
                thumb(image).save(folder/"thumb.png")
            data["thumb"] = f"/media/{uid}/thumb.png"
        return Asset(uid,module,name,paths,options,data,sample)

    def import_paths(self, module, paths):
        with self.lock:
            if module not in TYPES:
                raise Problem("未知素材类型", "Unknown asset type.")
            selected = sorted({p.resolve() for p in paths if p.suffix.lower() in TYPES[module]},key=natural_key)
            if not selected:
                raise Problem("没有可导入的素材", "No supported files selected.")
            if len(selected) > 240:
                raise Problem("每次最多导入 240 个文件", "Import up to 240 files at a time.")
            if module == "audio":
                groups = [[p] for p in selected]
            else:
                images = [p for p in selected if p.suffix.lower() in IMAGES]
                groups = ([images] if images else []) + [[p] for p in selected if p.suffix.lower() in VIDEOS]
            additions = []
            for paths in groups:
                title = paths[0].name if len(paths)==1 else paths[0].parent.name or paths[0].stem
                additions.append(self._asset(module,title,paths))
            self.assets.update({asset.id:asset for asset in additions})
            return [asset.public() for asset in additions]

    def load_samples(self, regenerate=False):
        with self.lock:
            if self.samples_loaded and not regenerate:
                return
            starter = RESOURCES/"starter" if (RESOURCES/"starter").exists() else RESOURCES/"build"/"starter"
            if regenerate:
                with publication(self.root/"Demo","GameAssets") as (stage,final):
                    demo.generate(stage,self.tools)
                starter = final
            elif not starter.exists():
                starter = self.session/"starter"
                demo.generate(starter,self.tools)
            catalog_path = starter/"catalog.json"
            catalog = json.loads(catalog_path.read_text(encoding="utf-8")) if catalog_path.is_file() else {}
            additions = [self._asset(*fields,sample=True,cached=catalog.get(fields[1]))
                         for fields in demo.samples(starter)]
            self.assets = {k:v for k,v in self.assets.items() if not v.sample}
            self.assets.update({asset.id:asset for asset in additions})
            self.samples_loaded = True
            return str(starter)

    def state(self):
        with self.lock:
            self.load_samples()
            return dict(assets=[v.public() for v in self.assets.values()],language=self.language,
                        output=str(self.output),version=VERSION)

    def thumbnail(self, uid: str, index: int):
        asset = self.assets.get(uid)
        if not asset or asset.module != "art" or not 0 <= index < len(asset.paths):
            raise Problem("图片不存在", "Image unavailable.")
        result = io.BytesIO()
        with self.lock:
            self.tools.check()
            thumb(open_image(asset.paths[index])).save(result, "PNG")
        return result.getvalue()

    def _render(self, job: Operation, asset: Asset, out: Path, preview: bool):
        opts = job.options
        tools = self.tools
        if isinstance(opts,Sprite):
            if preview and job.original:
                opts = opts.model_copy(update=dict(key=False,align="none",pixel=1,character=False))
            frames,pivot = sprites.render(asset.paths,opts,self.session,tools)
            return sprites.atlas(frames,pivot,opts,out,preview)
        if isinstance(opts,Art):
            return art.render(asset.paths,opts,out,tools,job.index if preview else None)
        return audio.render(asset.paths[0],opts,out,tools,job.variant if preview else None,preview and job.original)

    def execute(self, job: Operation, preview: bool):
        with self.lock:
            self.tools.check()
            asset = self.assets.get(job.asset)
            if not asset or job.options.module != asset.module:
                raise Problem("请重新选择素材", "Select an asset in the current tool.")
            start = time.monotonic()
            if preview:
                target = self.session/uuid.uuid4().hex[:16]
                target.mkdir()
                try:
                    result = self._render(job,asset,target,True)
                except BaseException:
                    shutil.rmtree(target,ignore_errors=True)
                    raise
                self.recent.append(target)
                if len(self.recent)>6:
                    shutil.rmtree(self.recent.pop(0),ignore_errors=True)
                return dict(**result,base="/media/"+target.name+"/")
            with publication(self.output,Path(asset.name).stem) as (stage,final):
                result = self._render(job,asset,stage,False)
                files = sorted(str(p.relative_to(stage)) for p in stage.rglob("*") if p.is_file())
                self.tools.check()
            return dict(**result,directory=str(final),files=files,seconds=round(time.monotonic()-start,2))
