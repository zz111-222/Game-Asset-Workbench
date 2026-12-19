"""Drive the actual pywebview page and capture WebView2's own rendering for visual QA."""
from __future__ import annotations

import json
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from desktop import run
from native_picker import choose

QA = ROOT/"qa"/"desktop"
QA.mkdir(parents=True,exist_ok=True)


def screenshot(window, name):
    from System import Action
    from System.IO import MemoryStream
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat

    stream = MemoryStream()
    task = []

    def capture():
        view = window.native.browser.webview.CoreWebView2
        task.append(view.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream))

    window.native.Invoke(Action(capture))
    assert task[0].Wait(6000)
    (QA/(name+".png")).write_bytes(bytes(stream.ToArray()))
    stream.Dispose()


class Page:
    def __init__(self,window):
        self.window = window
        self.js = window.evaluate_js

    def wait(self,expr="!loading && !busy && result!=null",seconds=22):
        deadline = time.monotonic()+seconds
        while time.monotonic()<deadline:
            if self.js("Boolean("+expr+")"):
                return
            time.sleep(0.09)
        raise TimeoutError(expr+" "+str(self.js("document.body.innerText.slice(-650)")))

    def click(self,selector):
        self.js("document.querySelector("+json.dumps(selector)+").click()")
        time.sleep(0.04)

    def action(self,action):
        self.click('[data-action="'+action+'"]')

    def option(self,key,value):
        self.js("""(() => {
            const input=document.querySelector('[data-option="%s"]');
            input.value=%s;
            input.dispatchEvent(new Event(input.type==='range'?'input':'change',{bubbles:true}));
        })()""" % (key,json.dumps(value)))

    def capture(self,name):
        self.wait()
        time.sleep(0.2)
        screenshot(self.window,name)

    def asset(self,name):
        self.js("document.querySelector('[data-asset][title=\""+name+"\"]').click()")
        self.wait()


def exercise(page):
    page.wait("document.body.dataset.ready==='true'")
    assert page.js("typeof window.pywebview.api.pick")=="function"
    page.click('[data-language="zh"]')
    page.wait("playing && result.count===12")
    start = page.js("frame")
    time.sleep(0.26)
    assert page.js("frame")!=start
    page.js("pause();moveTo(2)")
    page.capture("sprites-zh")
    print("Loaded",page.js("[innerWidth,innerHeight,asset.name,result.count,typeof window.pywebview.api.pick]"),flush=True)
    page.click('[data-language="en"]')
    page.capture("sprites-en")
    page.action("onion")
    page.action("next")
    assert page.js("onion && frame===3 && !playing")
    page.action("onion")
    page.click('[data-value="sheet"]')
    page.capture("atlas-en")
    assert page.js("sheet && result.columns===4")
    page.click('[data-value="animation"]')
    page.action("original")
    page.wait()
    assert page.js("result.frameWidth===252")
    page.action("original")
    page.wait()
    assert page.js("result.frameWidth===84")
    page.asset("Green Sprint.mp4")
    page.capture("video-en")
    page.action("eyedropper")
    page.wait()
    page.js("pickColor({offsetX:spriteArea.x+2,offsetY:spriteArea.y+2})")
    page.wait()
    assert page.js("!sampling && !original && opts.color.startsWith('#')")
    page.option("fps",6)
    page.wait()
    assert page.js("result.count===6")
    page.click('[data-module="art"]')
    page.capture("tile-en")
    page.click('[data-channel="normal"]')
    page.option("blend",7)
    page.option("blend",33)
    page.option("blend",19)
    page.wait()
    assert page.js("channel==='normal' && opts.blend===19 && result.files.normal==='normal.png'")
    page.capture("normal-en")
    page.asset("Roster")
    page.click('[data-index="2"]')
    page.wait()
    assert page.js("result.source==='hero_3.png'")
    page.capture("portrait-en")
    page.asset("Jewels")
    page.capture("icon-en")
    page.asset("Gilded Panel.png")
    page.option("stretch_w",580)
    page.wait()
    assert page.js("result.width===580")
    page.capture("slice-en")
    page.click('[data-language="zh"]')
    page.click('[data-module="audio"]')
    page.capture("sfx-zh")
    page.click('[data-variant="2"]')
    page.wait()
    assert page.js("result.name==='variant_02' && buffer.numberOfChannels===1")
    page.js("gain.gain.value=0")
    page.action("play")
    page.wait("voice && playing && position()>0.01",5)
    page.action("play")
    assert page.js("!playing")
    page.asset("Lantern Grove.wav")
    page.capture("bgm-zh")
    assert page.js("buffer.numberOfChannels===2 && result.loop.loopLength===buffer.length")
    page.action("export")
    page.wait("document.querySelector('dialog').open && !busy")
    exported = Path(page.js("published"))
    assert exported.is_relative_to(QA) and (exported/"loop.ogg").is_file()
    page.capture("published-zh")
    page.action("close")
    page.action("demo")
    page.wait("document.querySelector('dialog').open && !busy && !loading")
    assert (Path(page.js("published"))/"Green Sprint.mp4").is_file()
    page.action("close")
    assert page.js("performance.getEntriesByType('resource').every(entry=>entry.name.startsWith(location.origin+'/'))")
    page.window.resize(1040,680)
    page.asset("Ember Run")
    page.capture("compact-zh")
    page.click('[data-language="en"]')
    page.capture("compact-en")
    page.click('[data-language="zh"]')
    assert page.js("document.documentElement.scrollWidth===window.innerWidth")
    print("Rendering, rapid input, playback, demo and export passed.",flush=True)
    test_dir = QA/"本地选择 test"
    test_dir.mkdir(exist_ok=True)
    test_file = test_dir/"角色 01.png"
    shutil.copyfile(ROOT/"build"/"starter"/"Ember Run"/"ember_01.png",test_file)
    shutil.copyfile(ROOT/"build"/"starter"/"Ember Run"/"ember_02.png",test_dir/"角色 02.png")
    choose(page,"files",test_file)
    assert page.js("asset.name")==test_file.name, page.js("document.body.innerText.slice(-210)")
    choose(page,"folder",test_dir)
    assert page.js("asset.count===2 && result.count===2")
    destination = QA/"自定义输出"
    destination.mkdir(exist_ok=True)
    choose(page,"output",destination)
    assert Path(page.js("outputPath"))==destination, page.js("outputPath")
    choose(page,"files",None)
    assert page.js("result.count===2 && !window.bootError")
    print("Windows file, folder, output and cancel passed.",flush=True)


def main():
    errors = []
    (QA/"Workspace"/"preferences.json").unlink(missing_ok=True)
    def ready(window,work,url):
        try:
            print("Visible",url,flush=True)
            exercise(Page(window))
        except Exception:
            errors.append(traceback.format_exc())
            print(errors[-1],flush=True)
        finally:
            window.destroy()

    run(QA,ready)
    if errors:
        raise AssertionError(errors[0])
    print("WebView2 desktop checks passed.",flush=True)


if __name__=="__main__":
    main()
