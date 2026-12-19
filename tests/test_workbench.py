import hashlib
import http.client
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from desktop import serve
from engine.runtime import ROOT,Problem,Stopped,Tools,clean_name
from engine.settings import Operation
from engine.workspace import Workspace


class TestWorkbench(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/"qa")
        self.dir = Path(self.temp.name)
        self.work = Workspace(self.dir)
        self.starter = ROOT/"build"/"starter"

    def tearDown(self):
        self.work.close()
        self.temp.cleanup()

    def test_native_process_flags_and_shutdown(self):
        import _winapi
        calls = []
        original = _winapi.CreateProcess

        def create(*args):
            calls.append((args[1],args[5],args[8].dwFlags,args[8].wShowWindow))
            return original(*args)

        with patch.object(_winapi,"CreateProcess",create):
            self.work.tools.run(["-version"])
            self.work.tools.inspect(self.starter/"Star Pickup.wav","a")
        self.assertEqual(len(calls),2)
        for command,flags,startup,show in calls:
            self.assertIn(str(ROOT/"bin"),command)
            self.assertEqual(flags&subprocess.CREATE_NO_WINDOW,0x08000000)
            self.assertTrue(startup&subprocess.STARTF_USESHOWWINDOW)
            self.assertEqual(show,subprocess.SW_HIDE)
        self.work.close()
        self.assertFalse(self.work.tools.children)
        with self.assertRaises(Stopped):
            self.work.tools.run(["-version"])

    def test_icon_resolutions(self):
        with Image.open(ROOT/"packaging"/"app.ico") as image:
            self.assertEqual(image.ico.sizes(),{(n,n) for n in (16,20,24,32,40,48,64,96,128,256)})

    def test_preferences_survive_and_exports_do_not_overwrite(self):
        dest = self.dir/"中文 输出"
        dest.mkdir()
        self.work.preferences(language="en",output=dest)
        self.work.close()
        self.work = Workspace(self.dir)
        self.assertEqual((self.work.language,self.work.output),("en",dest))
        paths = [self.starter/"Ember Run"/"ember_02.png",self.starter/"Ember Run"/"ember_01.png"]
        asset, = self.work.import_paths("sprite",paths)
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
        job = Operation(asset=asset["id"],options=asset["options"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            outputs = list(pool.map(lambda _:self.work.execute(job,False),range(2)))
        self.assertNotEqual(outputs[0]["directory"],outputs[1]["directory"])
        self.assertTrue(all(Path(o["directory"]).parent==dest for o in outputs))
        self.assertEqual(before,[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths])
        self.assertFalse(list(dest.glob(".gaw-*")))
        self.assertEqual(clean_name("CON"),"_CON")

    def test_atomic_failed_batch_and_source_validation(self):
        source = self.dir/"测试 batch"
        source.mkdir()
        Image.new("RGBA",(64,40),"#8033ef").save(source/"01.png")
        (source/"02.png").write_bytes(b"invalid data")
        asset, = self.work.import_paths("art",source.iterdir())
        job = Operation(asset=asset["id"],options=asset["options"])
        with self.assertRaises(Problem):
            self.work.execute(job,False)
        self.assertEqual(list(self.work.output.iterdir()),[])
        with self.assertRaises(Problem):
            self.work.import_paths("sprite",[self.starter/"Star Pickup.wav"])
        with self.assertRaises(Problem):
            self.work.execute(Operation(asset=asset["id"],options={"module":"sprite"}),True)
        with self.assertRaises(Problem):
            self.work.thumbnail(asset["id"],-1)

    def test_media_types_local_endpoints_and_validation(self):
        server,thread,url = serve(self.work)
        port = int(url.split(":")[-1])
        def request(route,job=None,origin=url,mark=True):
            conn = http.client.HTTPConnection("127.0.0.1",port,timeout=15)
            try:
                headers = {"Content-Type":"application/json","Origin":origin}
                if mark:
                    headers["X-Workbench"] = "desktop"
                conn.request("POST" if job is not None else "GET",route,
                             json.dumps(job).encode() if job is not None else None,headers)
                response = conn.getresponse()
                return response.status,response.read(),response.getheader("Content-Type")
            finally:
                conn.close()
        try:
            self.assertIn("javascript",request("/app.js")[2])
            self.assertIn("text/css",request("/styles.css")[2])
            self.assertEqual(request("/api/health")[0],200)
            status,body,_ = request("/api/state")
            self.assertEqual(status,200)
            assets = json.loads(body)["assets"]
            self.assertEqual(len(assets),10)
            job = {"asset":assets[0]["id"],"options":assets[0]["options"]}
            self.assertEqual(request("/api/export",job,mark=False)[0],403)
            self.assertEqual(request("/api/export",job,origin="http://localhost:8080")[0],403)
            self.assertEqual(request("/api/preview",{"asset":"missing","options":{"module":"audio","formats":[]}})[0],422)
            status,body,_ = request("/api/preview",job)
            self.assertEqual(status,200)
            preview = json.loads(body)
            image = request(preview["base"]+preview["image"])
            self.assertEqual(image[0],200)
            self.assertEqual(image[2],"image/png")
            self.assertTrue(image[1].startswith(b"\x89PNG"))
            self.assertEqual(request("/media/abc/preview.wav")[0],404)
            self.assertEqual(request("/api/language/en",{})[0],200)
            self.assertEqual(self.work.language,"en")
        finally:
            server.should_exit=True
            thread.join(2)
            self.assertFalse(thread.is_alive())

    def test_published_files_belong_to_current_job(self):
        media = self.starter/"Moss Stone.png"
        item, = self.work.import_paths("art",[media])
        job = Operation(asset=item["id"],options=item["options"])
        outputs = [self.work.execute(job,True) for _ in range(8)]
        self.assertFalse((self.work.session/outputs[0]["base"].split("/")[2]).exists())
        self.assertEqual(len(self.work.recent),6)
        self.assertTrue(all(p.is_dir() for p in self.work.recent))
