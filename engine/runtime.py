from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
RESOURCES = Path(getattr(sys, "_MEIPASS", ROOT))
VERSION = "1.0.0"


class Problem(Exception):
    def __init__(self, zh: str, en: str, detail: str = ""):
        super().__init__(en)
        self.zh, self.en, self.detail = zh, en, detail

    def public(self):
        return {"zh": self.zh, "en": self.en, "detail": self.detail}


class Stopped(Problem):
    def __init__(self):
        super().__init__("处理已取消", "Processing cancelled")


class Tools:
    """Own the lifetime of every FFmpeg and FFprobe process, including shutdown races."""

    def __init__(self, audit=None):
        self.stopping = threading.Event()
        self.lock = threading.Lock()
        self.children: set[subprocess.Popen] = set()
        self.audit = audit

    def check(self):
        if self.stopping.is_set():
            raise Stopped()

    def stop(self):
        self.stopping.set()
        with self.lock:
            running = list(self.children)
        for proc in running:
            if proc.poll() is None:
                proc.kill()

    def run(self, args, *, probe=False, data=None, timeout=150, log="error"):
        tool = "ffprobe" if probe else "ffmpeg"
        exe = RESOURCES / "bin" / (tool + ".exe")
        command = [str(exe), "-hide_banner", "-v", log]
        if not probe:
            command += ["-nostdin", "-y", "-filter_threads", "2"]
        command.extend(map(str, args))
        flags = subprocess.CREATE_NO_WINDOW
        startup = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=subprocess.SW_HIDE)
        with self.lock:
            self.check()
            try:
                proc = subprocess.Popen(
                    command, cwd=exe.parent, shell=False,
                    stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    creationflags=flags, startupinfo=startup,
                )
            except OSError as exc:
                raise Problem("无法启动内置媒体工具", "Could not start the bundled media tool", str(exc)) from exc
            self.children.add(proc)
        try:
            if self.audit:
                self.audit(tool, proc.pid, flags)
            try:
                out, err = proc.communicate(input=data, timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                proc.kill()
                proc.communicate()
                raise Problem("媒体处理超时，请缩短素材", "Media processing timed out. Try a shorter clip.") from exc
            self.check()
            message = err.decode("utf-8", "replace").strip()
            if proc.returncode:
                raise Problem("媒体读取或编码失败", "Media read or encoding failed", message[-650:])
            return out, message
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            with self.lock:
                self.children.discard(proc)

    def inspect(self, path: Path, stream: str):
        try:
            raw, _ = self.run([
                "-protocol_whitelist", "file,pipe", "-select_streams", stream + ":0",
                "-show_entries", "stream=width,height,sample_rate,channels,duration,avg_frame_rate:stream_tags:format=duration",
                "-of", "json", path,
            ], probe=True, timeout=30)
            info = json.loads(raw)
            result = info["streams"][0]
            result["duration"] = float(result.get("duration") or info.get("format", {}).get("duration") or 0)
            return result
        except (KeyError, ValueError, IndexError) as exc:
            raise Problem("找不到所需的音视频轨道", "Required media stream not found", path.name) from exc


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def clean_name(title: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title).strip()[:64].rstrip(". ")
    if not name:
        return "Asset"
    if re.fullmatch(r"(CON|AUX|PRN|NUL|COM[1-9]|LPT[1-9])(\..*)?", name, re.I):
        name = "_" + name
    return name


@contextmanager
def publication(parent: Path, name: str):
    """Publish one complete directory with a single rename on the same volume."""
    parent.mkdir(parents=True, exist_ok=True)
    suffix = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    stage = parent / (".gaw-" + suffix)
    final = parent / (clean_name(name) + "_" + suffix)
    stage.mkdir()
    try:
        yield stage, final
        stage.rename(final)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
