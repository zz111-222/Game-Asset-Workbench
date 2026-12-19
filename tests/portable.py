"""Windows-only last-mile check. Deliberately depends on the Python standard library alone."""
from __future__ import annotations

import ctypes as ct
import hashlib
import http.client
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from ctypes import wintypes as wt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT/"qa"
NAME = "GameAssetWorkbench"
kernel = ct.WinDLL("kernel32",use_last_error=True)
user = ct.WinDLL("user32",use_last_error=True)
snapshot = kernel.CreateToolhelp32Snapshot
snapshot.argtypes = (wt.DWORD,wt.DWORD)
snapshot.restype = wt.HANDLE
kernel.CloseHandle.argtypes = (wt.HANDLE,)
ENUM = ct.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
user.IsWindowVisible.argtypes = (wt.HWND,)
user.GetClassNameW.argtypes = (wt.HWND,wt.LPWSTR,ct.c_int)
user.GetWindowThreadProcessId.argtypes = (wt.HWND,ct.POINTER(wt.DWORD))
user.PostMessageW.argtypes = (wt.HWND,wt.UINT,wt.WPARAM,wt.LPARAM)


class ProcessEntry(ct.Structure):
    _fields_ = [
        ("size",wt.DWORD),("usage",wt.DWORD),("pid",wt.DWORD),("heap",ct.c_size_t),
        ("module",wt.DWORD),("threads",wt.DWORD),("parent",wt.DWORD),("priority",wt.LONG),
        ("flags",wt.DWORD),("exe",wt.WCHAR*260),
    ]


class ModuleEntry(ct.Structure):
    _fields_ = [
        ("size",wt.DWORD),("id",wt.DWORD),("pid",wt.DWORD),("globalUse",wt.DWORD),
        ("processUse",wt.DWORD),("base",ct.c_void_p),("bytes",wt.DWORD),("module",wt.HMODULE),
        ("name",wt.WCHAR*256),("path",wt.WCHAR*260),
    ]


def list_entries(pid=0):
    cls,first,following,flags = (
        (ModuleEntry,kernel.Module32FirstW,kernel.Module32NextW,8|16) if pid else
        (ProcessEntry,kernel.Process32FirstW,kernel.Process32NextW,2)
    )
    first.argtypes = following.argtypes = (wt.HANDLE,ct.POINTER(cls))
    handle = snapshot(flags,pid)
    if handle == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        item = cls()
        item.size = ct.sizeof(item)
        valid = first(handle,ct.byref(item))
        result = {}
        while valid:
            if pid:
                result[item.name.casefold()] = Path(item.path)
            else:
                result[item.pid] = (item.parent,item.exe)
            valid = following(handle,ct.byref(item))
        return result
    finally:
        kernel.CloseHandle(handle)


def visible_classes(pids):
    classes = set()

    @ENUM
    def record(window,param):
        if user.IsWindowVisible(window):
            pid = wt.DWORD()
            user.GetWindowThreadProcessId(window,ct.byref(pid))
            if pid.value in pids:
                name = ct.create_unicode_buffer(160)
                user.GetClassNameW(window,name,len(name))
                classes.add(name.value)
        return True
    user.EnumWindows(record,0)
    return classes


class Monitor:
    def __init__(self,pid):
        self.seen = {pid:NAME+".exe"}
        self.parents = {}
        self.tool_windows = set()
        self.classes = set()
        self.count = 0
        self.error = None
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.observe,daemon=True)
        self.thread.start()

    def observe(self):
        try:
            while not self.done.is_set():
                processes = list_entries()
                while True:
                    new = {pid:name for pid,(parent,name) in processes.items() if parent in self.seen and pid not in self.seen}
                    if not new:
                        break
                    self.parents.update({pid:processes[pid][0] for pid in new})
                    self.seen.update(new)
                self.classes.update(visible_classes(self.seen))
                tools = {pid for pid,name in self.seen.items()
                         if pid in processes and name.lower() in {"conhost.exe","ffmpeg.exe","ffprobe.exe"}}
                if tools:
                    self.tool_windows.update(visible_classes(tools))
                self.count += 1
                self.done.wait(0.018)
        except Exception as exc:
            self.error = exc

    def stop(self):
        self.done.set()
        self.thread.join(1)
        if self.error:
            raise self.error


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def request(port,route,payload=None):
    conn = http.client.HTTPConnection("127.0.0.1",port,timeout=75)
    try:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        conn.request("POST" if data is not None else "GET",route,body=data,
                     headers={"Content-Type":"application/json","X-Workbench":"desktop"})
        response = conn.getresponse()
        body = response.read()
        if response.status != 200:
            raise RuntimeError((route,response.status,body[:650]))
        if route.startswith("/api/"):
            return json.loads(body)
        return body,response.getheader("Content-Type")
    finally:
        conn.close()


def audit_log(release,pid):
    path = release/"Workspace"/"diagnostics.jsonl"
    if not path.exists():
        return []
    result = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.endswith("}"):
            event = json.loads(line)
            if event["pid"]==pid:
                result.append(event)
    return result


def wait_for(read,timeout=30):
    deadline = time.monotonic()+timeout
    while time.monotonic()<deadline:
        value = read()
        if value:
            return value
        time.sleep(0.035)
    raise TimeoutError("No matching event before the deadline.")


def test_assets(port,release):
    state = request(port,"/api/demo",{})
    folder = Path(state["directory"])
    assert folder.is_relative_to(release/"Demo")
    assert (folder/"Green Sprint.mp4").stat().st_size>1000
    assert len(state["assets"])==10
    completed = []
    for asset in state["assets"]:
        payload = {"asset":asset["id"],"options":asset["options"]}
        preview = request(port,"/api/preview",payload)
        info = request(port,"/api/export",payload)
        out = Path(info["directory"])
        assert out.is_relative_to(release/"Exports")
        assert all((out/file).stat().st_size for file in info["files"])
        opts = asset["options"]
        if asset["module"]=="sprite":
            assert preview["count"]==info["count"]==(8 if asset["name"]=="Prism" else 12)
            for engine in ["godot","unity","rpgmaker"]:
                assert len(read_json(out/(engine+".json"))["frames"])==info["count"]
            assert struct.unpack(">II",(out/"sheet.png").read_bytes()[16:24])==(info["width"],info["height"])
        elif asset["module"]=="art":
            assert info["count"]==asset["count"]
            assert len(read_json(out/"art.json")["items"])==asset["count"]
            if opts["mode"]=="tile":
                assert all((out/(name+".png")).exists() for name in ["tile","normal","height"])
        else:
            items = read_json(out/"audio.json")["items"]
            if opts["mode"]=="bgm":
                assert items[0]["loop"]["loopLength"]==preview["samples"]
                assert b"LOOPLENGTH=" in (out/"loop.ogg").read_bytes()[:4096]
            else:
                expected = 8641 if asset["name"]=="Star Pickup.wav" else 4800
                assert items[0]["trimSamples"]==expected and len(items)==4
            for item in items:
                assert (out/(item["name"]+".ogg")).read_bytes()[:4]==b"OggS"
                assert (out/(item["name"]+".wav")).read_bytes()[:4]==b"RIFF"
        completed.append({"name":asset["name"],"files":len(info["files"])})
    assert len(completed)==10
    print("Packaged routes tested",len(completed),flush=True)
    return completed


def start_exe(release, diagnostics=True):
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("PYTHON","VIRTUAL_ENV","CONDA","UV_","_PYI"))}
    system = Path(os.environ["SystemRoot"])
    env["PATH"] = os.pathsep.join(map(str,[system/"System32",system]))
    args = [str(release/(NAME+".exe"))]
    if diagnostics:
        args.append("--diagnostics")
    return subprocess.Popen(args,cwd=QA,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)


def plain_launch(release):
    """Open the EXE with no arguments and wait for its own top-level window and first sheet."""
    start = time.monotonic()
    app = start_exe(release,diagnostics=False)
    monitor = Monitor(app.pid)
    handles = []

    @ENUM
    def visit(hwnd,param):
        owner = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd,ct.byref(owner))
        if owner.value==app.pid and user.IsWindowVisible(hwnd):
            title = ct.create_unicode_buffer(200)
            user.GetWindowTextW(hwnd,title,len(title))
            if title.value=="Game Asset Workbench":
                handles.append(hwnd)
        return True

    def visible():
        user.EnumWindows(visit,0)
        return handles

    try:
        wait_for(visible,40)
        window_time = time.monotonic()-start
        wait_for(lambda:any((release/"Workspace").glob("session-*/*/sheet.png")),25)
        ready_time = time.monotonic()-start
        time.sleep(0.4)
        close_at = time.monotonic()
        assert user.PostMessageW(handles[0],0x10,0,0)
        app.wait(timeout=5)
        assert app.returncode==0
        while set(monitor.seen).intersection(list_entries()) and time.monotonic()-close_at<5:
            time.sleep(0.025)
        monitor.stop()
        elapsed = time.monotonic()-close_at
        assert elapsed<5 and not set(monitor.seen).intersection(list_entries())
        assert "ConsoleWindowClass" not in monitor.classes and not monitor.tool_windows
        assert all(name.lower() in {"msedgewebview2.exe",NAME.lower()+".exe"} for name in monitor.seen.values())
        assert not list((release/"Workspace").glob("session-*"))
        print("No arguments, closed",round(elapsed,3),"s",flush=True)
        return dict(scenario="plain",pid=app.pid,windowSeconds=round(window_time,3),
                    firstPreviewSeconds=round(ready_time,3),closeSeconds=round(elapsed,3),
                    samples=monitor.count,processes=sorted(set(monitor.seen.values())),trackedChildren=len(monitor.seen)-1,
                    visibleWindowClasses=sorted(monitor.classes),mediaStarts=0,residual=0,visibleMediaWindows=[])
    finally:
        if app.poll() is None:
            if handles:
                user.PostMessageW(handles[0],0x10,0,0)
            try:
                app.wait(timeout=5)
            except subprocess.TimeoutExpired:
                app.kill()
                app.wait()
        monitor.stop()


def launch(release,scenario):
    start = time.monotonic()
    app = start_exe(release)
    monitor = Monitor(app.pid)
    hwnd = None

    def event(kind):
        if app.poll() is not None:
            log = release/"startup-error.log"
            error = log.read_text(encoding="utf-8")[-1800:] if log.exists() else "No error log"
            raise RuntimeError((app.returncode,error))
        return next((item for item in audit_log(release,app.pid) if item["event"]==kind),None)

    try:
        service = wait_for(lambda:event("service"),50)
        port = int(service["url"].rsplit(":",1)[1])
        window = wait_for(lambda:event("visible"),45)
        hwnd = window["handle"]
        assert window["renderer"]=="edgechromium" and user.IsWindowVisible(hwnd)
        startup = time.monotonic()-start
        preview_event = wait_for(lambda:event("preview"),30)
        preview_time = time.monotonic()-start
        if not preview_event["ready"]:
            print("Startup events",audit_log(release,app.pid),flush=True)
            print("Runtime log",(release/"Workspace"/"workbench.log").read_text(encoding="utf-8")[-2200:],flush=True)
            print("JavaScript",request(port,"/app.js")[1],flush=True)
            assets = request(port,"/api/state")["assets"]
            print("Initial preview",request(port,"/api/preview",{"asset":assets[0]["id"],"options":assets[0]["options"]}),flush=True)
        assert preview_event["ready"],"Initial preview failed to render"
        pid = wt.DWORD()
        user.GetWindowThreadProcessId(hwnd,ct.byref(pid))
        assert pid.value==app.pid
        modules = list_entries(app.pid)
        included = []
        for key in ("python313.dll","cv2.pyd","webview2loader.dll"):
            assert key in modules and modules[key].is_relative_to(release/"_internal"),(key,modules.get(key))
            included.append(key)
        for key in ("Python.Runtime","Microsoft.Web.WebView2.Core","Microsoft.Web.WebView2.WinForms"):
            path = Path(preview_event["assemblies"][key])
            assert path.is_relative_to(release/"_internal") and path.is_file(),path
            included.append(path.name)
        assert all(".venv" not in str(path).lower() for path in modules.values())
        print("Window visible",scenario,app.pid,round(startup,3),included,flush=True)
        assert request(port,"/api/health")["ready"]
        assert "javascript" in request(port,"/app.js")[1]
        state = request(port,"/api/state")
        jobs = []
        cancelled = []
        if scenario=="normal":
            jobs = test_assets(port,release)
        if scenario=="busy":
            sfx = next(asset for asset in state["assets"] if asset["name"]=="Star Pickup.wav")
            payload = dict(asset=sfx["id"],options=dict(sfx["options"],variants=12))

            def export():
                try:
                    request(port,"/api/export",payload)
                except (RuntimeError,OSError,http.client.HTTPException) as exc:
                    cancelled.append(type(exc).__name__)

            thread = threading.Thread(target=export,daemon=True)
            thread.start()

            def encoding():
                if not any((release/"Exports").glob(".gaw-*/sfx.wav")):
                    return False
                return any(name.lower()=="ffmpeg.exe" and parent==app.pid for parent,name in list_entries().values())
            wait_for(encoding,20)
        elif scenario=="idle":
            time.sleep(1.0)
        close_at = time.monotonic()
        assert user.PostMessageW(hwnd,0x10,0,0)
        app.wait(timeout=5)
        assert app.returncode==0,app.returncode
        events = audit_log(release,app.pid)
        processes = [e for e in events if e["event"]=="process"]
        tracked = set(monitor.seen)|{e["child"] for e in processes}
        residual = set()
        while True:
            current = list_entries()
            residual = (tracked|set(monitor.seen)).intersection(current)
            if not residual or time.monotonic()-close_at>=5:
                break
            time.sleep(0.025)
        elapsed = time.monotonic()-close_at
        monitor.stop()
        assert elapsed<5 and not residual,(elapsed,residual)
        if scenario=="idle":
            assert not processes, "The precomputed starter library should not launch media tools"
        else:
            assert processes and all(e["flags"]&subprocess.CREATE_NO_WINDOW for e in processes)
        assert any(v.lower()=="msedgewebview2.exe" for v in monitor.seen.values())
        assert not any(v.lower() in {"cmd.exe","powershell.exe","pwsh.exe","python.exe","pythonw.exe"}
                       for v in monitor.seen.values()),monitor.seen
        media_ids = {e["child"] for e in processes}
        hosts = {pid for pid,name in monitor.seen.items() if name.lower()=="conhost.exe"}
        assert all(monitor.parents[pid] in media_ids for pid in hosts)
        assert all(pid in media_ids for pid,v in monitor.seen.items() if v.lower() in {"ffmpeg.exe","ffprobe.exe"})
        assert "ConsoleWindowClass" not in monitor.classes and not monitor.tool_windows
        assert any(e["event"]=="closed" for e in events)
        cleanup = next(e["time"] for e in events if e["event"]=="closed")-next(e["time"] for e in events if e["event"]=="closing")
        assert not list((release/"Exports").glob(".gaw-*"))
        assert not list((release/"Workspace").glob("session-*"))
        with socket.socket() as sock:
            sock.settimeout(0.3)
            assert sock.connect_ex(("127.0.0.1",port))!=0
        if scenario=="busy":
            thread.join(1)
            assert cancelled,cancelled
        print("Closed",scenario,round(elapsed,3),"s, children",len(tracked)-1,"residual",len(residual),flush=True)
        return dict(scenario=scenario,pid=app.pid,windowSeconds=round(startup,3),firstPreviewSeconds=round(preview_time,3),
                    closeSeconds=round(elapsed,3),cleanupSeconds=round(cleanup,3),
                    residual=len(residual),processes=sorted(set(monitor.seen.values())),samples=monitor.count,
                    hiddenConsoleHosts=len(hosts),visibleMediaWindows=sorted(monitor.tool_windows),
                    mediaStarts=len(processes),creationFlags=sorted({hex(e["flags"]) for e in processes}),
                    visibleWindowClasses=sorted(monitor.classes),bundledModules=included,trackedChildren=len(tracked)-1,
                    jobs=jobs,cancelled=cancelled,portClosed=True)
    finally:
        if app.poll() is None:
            if hwnd:
                user.PostMessageW(hwnd,0x10,0,0)
            try:
                app.wait(timeout=5)
            except subprocess.TimeoutExpired:
                app.kill()
                app.wait()
        monitor.stop()


@contextmanager
def isolated():
    # Prove the application cannot resolve anything through the development interpreter.
    src = ROOT/".venv"
    parked = ROOT/(".venv-disabled-"+uuid.uuid4().hex[:10])
    assert src.resolve().parent==ROOT and parked.resolve().parent==ROOT
    assert not Path(sys.executable).resolve().is_relative_to(src)
    assert (src/"pyvenv.cfg").is_file() and not parked.exists()
    src.rename(parked)
    try:
        assert not src.exists()
        yield
    finally:
        parked.rename(src)


def main():
    QA.mkdir(exist_ok=True)
    candidate = "--candidate" in sys.argv
    results = {"venvDisconnected":True,"path":"Windows System32 + Windows","cases":[]}
    with tempfile.TemporaryDirectory(prefix="离线验收 ",dir=QA) as tmp:
        work = Path(tmp).resolve()
        assert work.parent==QA.resolve()
        release = work/NAME
        if candidate:
            original = Path(read_json(ROOT/"build"/"candidate.json")["folder"])
            assert original.is_relative_to(ROOT/"build")
            shutil.copytree(original,release)
        else:
            archive = next((ROOT/"dist").glob(NAME+"-*-Windows-x64.zip"))
            results["zip"]=archive.name
            with archive.open("rb") as stream:
                results["zipSha256"]=hashlib.file_digest(stream,"sha256").hexdigest()
            assert results["zipSha256"]==read_json(ROOT/"build"/"release.json")["zipSha256"]
            with zipfile.ZipFile(archive) as z:
                for item in z.namelist():
                    assert (work/item).resolve().is_relative_to(release)
                z.extractall(work)
            packaged = sorted(p.relative_to(release) for p in release.rglob("*") if p.is_file())
            assert packaged==sorted(p.relative_to(ROOT/"dist"/NAME) for p in (ROOT/"dist"/NAME).rglob("*") if p.is_file())
            for item in packaged:
                with (release/item).open("rb") as a, (ROOT/"dist"/NAME/item).open("rb") as b:
                    assert hashlib.file_digest(a,"sha256").digest()==hashlib.file_digest(b,"sha256").digest()
            results["hashedFiles"]=len(packaged)
        with isolated():
            if not candidate:
                results["cases"].append(plain_launch(release))
            for scenario in (["idle","busy"] if candidate else ["normal","busy","idle"]):
                results["cases"].append(launch(release,scenario))
    results["venvRestored"]=(ROOT/".venv"/"Scripts"/"python.exe").is_file()
    path = QA/("candidate.json" if candidate else "portable.json")
    path.write_text(json.dumps(results,indent=2),encoding="utf-8")
    print("PASS",path,flush=True)


if __name__=="__main__":
    main()
