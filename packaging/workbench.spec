# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules
from PyInstaller.utils.win32 import versioninfo as vi

root = Path(SPECPATH).parent
name = "GameAssetWorkbench"
icon = str(root / "packaging" / "app.ico")
hidden = [
    "webview.platforms.winforms", "webview.platforms.edgechromium", "webview.platforms.win32",
    "clr", "pythonnet", "clr_loader", "_cffi_backend", "anyio._backends._asyncio",
    "msvcrt", "winreg", "_winapi", "wave",
]
for pkg in ("uvicorn", "fastapi"):
    hidden.extend(collect_submodules(pkg,filter=lambda module: ".tests" not in module))

analysis = Analysis(
    [str(root/"app.py")],
    pathex=[str(root)],
    binaries=[(str(root/"bin"/program),"bin") for program in ("ffmpeg.exe","ffprobe.exe")],
    datas=[
        (str(root/"web"),"web"),
        (str(root/"build"/"starter"),"starter"),
        (icon,"packaging"),
        *collect_data_files("pythonnet",includes=["runtime/*.deps.json"]),
    ],
    hiddenimports=hidden,
    excludes=["test","tests","pytest","_pytest","tkinter","IPython","psutil",
              "matplotlib","pandas","scipy","numpy.tests","numpy.testing.tests","PyInstaller",
              "webview.platforms.android","webview.platforms.cef","webview.platforms.cocoa",
              "webview.platforms.gtk","webview.platforms.qt"],
)

info = vi.VSVersionInfo(
    ffi=vi.FixedFileInfo(filevers=(1,0,0,0),prodvers=(1,0,0,0)),
    kids=[
        vi.StringFileInfo([vi.StringTable("040904B0",[
            vi.StringStruct("FileDescription","Game Asset Workbench"),
            vi.StringStruct("FileVersion","1.0.0.0"),
            vi.StringStruct("ProductName","Game Asset Workbench"),
            vi.StringStruct("ProductVersion","1.0.0"),
            vi.StringStruct("OriginalFilename",name+".exe"),
        ])]),
        vi.VarFileInfo([vi.VarStruct("Translation",[1033,1200])]),
    ],
)

pyz = PYZ(analysis.pure)
exe = EXE(pyz,analysis.scripts,[],exclude_binaries=True,name=name,console=False,
          upx=False,icon=icon,version=info)
# Video always uses bin/ffmpeg.exe. cv2 is used for array operations only.
binaries = [entry for entry in analysis.binaries if "opencv_videoio_ffmpeg" not in entry[0]]
# pywebview checks all three runtime directories when importing its Edge backend.
data = [entry for entry in analysis.datas if not entry[0].endswith(".jar")]
bundle = COLLECT(exe,binaries,data,name=name,upx=False)
