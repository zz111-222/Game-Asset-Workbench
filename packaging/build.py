"""Rebuild in an isolated staging directory and publish a verified Windows x64 onedir."""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import shutil
import struct
import sys
import time
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine.runtime import Tools, VERSION, write_json
from engine.demo import generate

NAME = "GameAssetWorkbench"
DIST = ROOT/"dist"
BUILD = ROOT/"build"
ARCHIVE = f"{NAME}-{VERSION}-Windows-x64.zip"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def validate_bundle(release):
    app = release/(NAME+".exe")
    with app.open("rb") as f:
        f.seek(0x3c)
        pe = struct.unpack("<I",f.read(4))[0]
        f.seek(pe)
        assert f.read(6)==b"PE\0\0\x64\x86","Expected x64 Windows binary"
        f.seek(pe+24+68)
        assert struct.unpack("<H",f.read(2))[0]==2,"Expected GUI subsystem"
    resources = release/"_internal"
    for relative in ["bin/ffmpeg.exe","bin/ffprobe.exe","web/app.js","web/styles.css","web/index.html",
                     "web/icons.js","web/logo.png","packaging/app.ico","starter/Green Sprint.mp4",
                     "starter/Green Sprint.mp4.thumb.png","starter/catalog.json",
                     "cv2/cv2.pyd","python313.dll","webview/js/api.js","webview/js/finish.js",
                     "pythonnet/runtime/Python.Runtime.dll","pythonnet/runtime/Python.Runtime.deps.json",
                     "webview/lib/Microsoft.Web.WebView2.Core.dll","webview/lib/Microsoft.Web.WebView2.WinForms.dll",
                     "webview/lib/runtimes/win-x64/native/WebView2Loader.dll",
                     "webview/lib/runtimes/win-x86/native/WebView2Loader.dll",
                     "webview/lib/runtimes/win-arm64/native/WebView2Loader.dll",
                     "clr_loader/ffi/dlls/amd64/ClrLoader.dll"]:
        assert (resources/relative).is_file(),relative
    for name in ("ffmpeg.exe","ffprobe.exe"):
        assert sha256(resources/"bin"/name)==sha256(ROOT/"bin"/name)
    for path in release.rglob("*"):
        parts = set(path.relative_to(release).parts)
        assert not parts.intersection({".venv","__pycache__","qa","Workspace","Exports","Demo"}),path


def notices(release):
    text = ["Game Asset Workbench "+VERSION+" | Component notices\n"]
    for name in sorted(importlib.metadata.distributions(),key=lambda d:d.name.casefold()):
        if name.name.casefold() in {"psutil","pefile","pywin32-ctypes","altgraph","pyinstaller-hooks-contrib"}:
            continue
        text.append("\n\n"+name.name+" "+name.version+"\n")
        for file in name.files or ():
            if ".dist-info" in str(file) and file.name.upper().startswith(("LICENSE","COPYING","NOTICE")):
                text.append(file.locate().read_text(encoding="utf-8",errors="replace"))
    license_file = Path(sys.base_prefix)/"LICENSE.txt"
    if license_file.exists():
        text.append(license_file.read_text(encoding="utf-8",errors="replace"))
    for flag in ("-version","-L"):
        raw,_ = Tools().run([flag])
        text.append(raw.decode("utf-8","replace").replace("\r",""))
    text.append("FFmpeg 6.0, https://ffmpeg.org/releases/ffmpeg-6.0.tar.xz\nhttps://www.gyan.dev/ffmpeg/builds/\n")
    (release/"Third-party notices.txt").write_text("\n".join(text),encoding="utf-8",newline="\n")


def archive(release, destination):
    entries = sorted(p for p in release.rglob("*") if p.is_file())
    files = {p.relative_to(release.parent).as_posix():p for p in entries}
    with zipfile.ZipFile(destination,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for name,path in files.items():
            z.write(path,name)
    with zipfile.ZipFile(destination) as z:
        assert sorted(files)==sorted(z.namelist())
        for name,path in files.items():
            with z.open(name) as stream:
                assert hashlib.file_digest(stream,"sha256").hexdigest()==sha256(path),name
    return dict(files=len(entries),folderBytes=sum(p.stat().st_size for p in entries),
                exeBytes=(release/(NAME+".exe")).stat().st_size,zipBytes=destination.stat().st_size,
                zipSha256=sha256(destination),exeSha256=sha256(release/(NAME+".exe")))


def build():
    if Path(sys.prefix).resolve() != ROOT/".venv" or sys.version_info[:2] != (3,13):
        raise SystemExit("Build with .venv\\Scripts\\python.exe (3.13 x64).")
    os.chdir(ROOT)
    BUILD.mkdir(exist_ok=True)
    os.environ["PYINSTALLER_CONFIG_DIR"] = str(BUILD/"pyi-config")
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    from PyInstaller.__main__ import run
    from make_icon import generate_icon
    generate_icon()
    generate(BUILD/"starter",Tools(),starter=True)
    stage = BUILD/("release-"+uuid.uuid4().hex[:10])
    run(["--noconfirm","--log-level","WARN","--workpath",str(BUILD/"pyinstaller"),
         "--distpath",str(stage),str(ROOT/"packaging"/"workbench.spec")])
    release = stage/NAME
    validate_bundle(release)
    if "--stage-only" in sys.argv:
        write_json(BUILD/"candidate.json",dict(folder=str(release)))
        print("Staged and validated",release)
        return
    for doc,filename in [("README.md","使用说明.txt"),("README.en.md","User Guide.txt")]:
        source = (ROOT/doc).read_text(encoding="utf-8")
        (release/filename).write_text(source,encoding="utf-8-sig")
    notices(release)
    report = archive(release,stage/ARCHIVE)
    DIST.mkdir(exist_ok=True)
    # Preserve any previous build, including user-created exports or preferences.
    if (DIST/NAME).exists() or (DIST/ARCHIVE).exists():
        backup = BUILD/("previous-"+time.strftime("%Y%m%d-%H%M%S")+"-"+uuid.uuid4().hex[:4])
        backup.mkdir()
        for item in (NAME,ARCHIVE):
            if (DIST/item).exists():
                (DIST/item).rename(backup/item)
    release.rename(DIST/NAME)
    (stage/ARCHIVE).rename(DIST/ARCHIVE)
    write_json(BUILD/"release.json",report)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    build()
