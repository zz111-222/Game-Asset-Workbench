from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import logging
import os
import socket
import sys
import threading
import time
from http.client import HTTPConnection, HTTPException
from pathlib import Path

import uvicorn
import webview

from engine.runtime import ROOT, RESOURCES, Problem, Tools
from engine.workspace import TYPES, Workspace
from server import create_app

TITLE = "Game Asset Workbench"
BACKGROUND = "#14151b"


def window_size():
    screen = ctypes.windll.user32
    area = wintypes.RECT()
    if not screen.SystemParametersInfoW(48, 0, ctypes.byref(area), 0):
        return 1280, 760
    scale = screen.GetDpiForSystem()/96 if hasattr(screen,"GetDpiForSystem") else 1
    width = int((area.right-area.left)/scale)
    height = int((area.bottom-area.top)/scale)
    return max(960,min(1420,width-24)),max(600,min(920,height-20))


class Native:
    """The file system boundary. Only the Windows picker grants access to new paths."""

    def __init__(self, work: Workspace):
        self._work = work
        self._picker = threading.Lock()
        self._previous = work.root

    def pick(self, module, action):
        work = self._work
        if not self._picker.acquire(blocking=False):
            return {"cancelled":True}
        try:
            if module not in TYPES or action not in ("files","folder","output"):
                raise Problem("未知选择类型", "Unknown selection.")
            window = webview.windows[0]
            directory = work.output if action=="output" and work.output.is_dir() else self._previous
            if action == "files":
                extensions = ";".join("*"+ext for ext in sorted(TYPES[module]))
                name = "支持的素材" if work.language == "zh" else "Supported assets"
                selected = window.create_file_dialog(webview.FileDialog.OPEN,directory=str(directory),
                                                     allow_multiple=True,file_types=(f"{name} ({extensions})",))
            else:
                selected = window.create_file_dialog(webview.FileDialog.FOLDER,directory=str(directory))
            if not selected:
                return {"cancelled":True}
            path = Path(selected[0])
            if action == "output":
                return work.preferences(output=path)
            self._previous = path if action=="folder" else path.parent
            sources = (p for p in path.iterdir() if p.is_file()) if action=="folder" else map(Path,selected)
            return {"assets":work.import_paths(module,sources)}
        except Problem as exc:
            return {"error":exc.public()}
        except OSError as exc:
            return {"error":Problem("无法读取所选目录","Cannot access the selected folder.",str(exc)).public()}
        finally:
            self._picker.release()


def serve(work):
    sock = socket.socket()
    sock.bind(("127.0.0.1",0))
    host,port = sock.getsockname()
    cfg = uvicorn.Config(create_app(work),host=host,port=port,log_config=None,access_log=False,
                         loop="asyncio",http="h11",ws="none",timeout_graceful_shutdown=1)
    server = uvicorn.Server(cfg)
    thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},name="workbench-http",daemon=True)
    thread.start()
    deadline = time.monotonic()+20
    while thread.is_alive() and time.monotonic()<deadline:
        if server.started:
            conn = HTTPConnection(host,port,timeout=1)
            try:
                conn.request("GET","/api/health")
                if conn.getresponse().status == 200:
                    return server,thread,f"http://{host}:{port}"
            except (OSError,HTTPException):
                pass
            finally:
                conn.close()
        time.sleep(0.04)
    server.should_exit = True
    sock.close()
    raise RuntimeError("Local service unavailable / 本地服务启动失败")


def run(root=ROOT, on_ready=None):
    state_dir = root/"Workspace"
    state_dir.mkdir(exist_ok=True)
    logging.basicConfig(filename=state_dir/"workbench.log",level=logging.WARNING,encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    diagnostics = "--diagnostics" in sys.argv
    audit_lock = threading.Lock()

    def record(kind, **fields):
        if diagnostics:
            item = dict(event=kind,time=time.time(),pid=os.getpid(),**fields)
            with audit_lock, (state_dir/"diagnostics.jsonl").open("a",encoding="utf-8") as stream:
                stream.write(json.dumps(item)+"\n")

    def audit(tool, pid, flags):
        record("process",tool=tool,child=pid,flags=flags)

    work = Workspace(root,Tools(audit if diagnostics else None))
    server,thread,url = serve(work)
    record("service",url=url)

    def stop():
        if not work.tools.stopping.is_set():
            record("closing")
            work.tools.stop()
            server.should_exit = True

    try:
        os.environ["WEBVIEW2_DEFAULT_BACKGROUND_COLOR"] = "FF"+BACKGROUND[1:]
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
            "--disable-background-networking --disable-component-update --disable-sync --no-first-run"
        )
        width,height = window_size()
        window = webview.create_window(TITLE,url,js_api=Native(work),width=width,height=height,
                                       min_size=(min(1040,width),min(680,height)),hidden=True,background_color=BACKGROUND,
                                       text_select=True,zoomable=True,resizable=True)

        def ready():
            if not window.events.loaded.wait(25):
                window.destroy()
                return
            handle = window.native.Handle.ToInt64()
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(handle),20,ctypes.byref(dark),4)
            if work.tools.stopping.is_set():
                return
            # WebView2 throttles timers and image decoding until the control becomes visible.
            window.show()
            record("visible",handle=handle,renderer=webview.renderer)
            if diagnostics:
                deadline = time.monotonic()+25
                while time.monotonic()<deadline and not work.tools.stopping.is_set():
                    if window.evaluate_js("document.body.dataset.ready === 'true'"):
                        from System import AppDomain
                        assemblies = {str(a.GetName().Name):str(a.Location)
                                      for a in AppDomain.CurrentDomain.GetAssemblies()
                                      if str(a.GetName().Name) in {"Python.Runtime","Microsoft.Web.WebView2.Core",
                                                                   "Microsoft.Web.WebView2.WinForms"}}
                        record("preview",ready=True,assemblies=assemblies)
                        break
                    time.sleep(0.12)
                else:
                    if not work.tools.stopping.is_set():
                        record("preview",ready=False,message=window.evaluate_js("document.body.innerText.slice(-500)"))
            if on_ready:
                on_ready(window,work,url)

        window.events.initialized += lambda renderer: renderer=="edgechromium"
        window.events.closing += stop
        webview.start(ready,gui="edgechromium",private_mode=True,storage_path=str(work.session/"WebView2"),
                      icon=str(RESOURCES/"packaging"/"app.ico"))
        if webview.renderer != "edgechromium" or not window.events.loaded.is_set():
            raise RuntimeError("Check the Microsoft Edge WebView2 Runtime / 请检查 WebView2 运行时")
    finally:
        stop()
        thread.join(timeout=1.2)
        work.close()
        record("closed")
