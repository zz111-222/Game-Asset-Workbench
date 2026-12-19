import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

from engine import sprites
from engine.demo import fox
from engine.images import natural_key
from engine.runtime import ROOT, Problem,Tools
from engine.settings import Sprite


class TestSprites(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT/"qa")
        self.dir = Path(self.tmp.name)
        self.tools = Tools()

    def tearDown(self):
        self.tools.stop()
        self.tmp.cleanup()

    def test_natural_order_unicode(self):
        paths = [Path("角色 12.png"),Path("角色 9.png"),Path("角色 02.png")]
        self.assertEqual(sorted(paths,key=natural_key),list(reversed(paths)))

    def test_video_sampling_and_key(self):
        clip = ROOT/"build"/"starter"/"Green Sprint.mp4"
        frames, pivot = sprites.render([clip],Sprite(fps=8,start=0.25,limit=4,key=True,color="#23cd77",
                                                     tolerance=43,softness=65,pixel=3),self.dir,self.tools)
        self.assertEqual(len(frames),4)
        self.assertEqual(frames[0].size,(84,76))
        for image in frames:
            self.assertEqual(image.getpixel((0,0)),(0,0,0,0))
            self.assertGreater(np.count_nonzero(np.asarray(image)[...,3]),800)
            self.assertEqual(sprites.anchor(image,"feet")[1],pivot[1])
        with self.assertRaises(Problem):
            sprites.render([clip],Sprite(start=20),self.dir,self.tools)

    def test_opaque_and_feathered_edges(self):
        for bg,rgb in [("#ffffff",(255,255,255)),("#00ff00",(0,255,0))]:
            foreground = np.array([144,50,25])
            im = Image.new("RGBA",(24,32),bg)
            pen = ImageDraw.Draw(im)
            pen.rectangle((9,3,20,29),tuple(foreground.tolist())+(255,))
            blend = tuple(((foreground+rgb)//2).tolist())+(255,)
            pen.line((8,3,8,29),blend)
            options = Sprite(key=True,color=bg,tolerance=4,softness=100,despill=100)
            fixed = sprites.matte(im,options)
            self.assertEqual(fixed.getpixel((0,0))[3],0)
            self.assertEqual(fixed.getpixel((12,16)),(144,50,25,255))
            edge = fixed.getpixel((8,16))
            self.assertLess(np.linalg.norm(np.array(edge[:3])-foreground),4)
            self.assertTrue(120<=edge[3]<=135,edge)
        im = Image.new("RGBA",(3,3),(10,11,19,88))
        self.assertEqual(sprites.matte(im,Sprite(key=True,softness=0)).getpixel((1,1))[3],88)

    def test_stripe_boundaries_and_pixel_grid(self):
        im = Image.new("RGBA",(65,766),"white")
        ImageDraw.Draw(im).rectangle((16,7,45,754),"#5247ac")
        out = sprites.matte(im,Sprite(key=True))
        self.assertEqual(out.getbbox(),(16,7,46,755))
        self.assertTrue((np.asarray(out)[250:262,16,3]==255).all())
        snapped = sprites.pixel_snap(out,3)
        self.assertEqual(snapped.size,(22,255))
        self.assertEqual(set(np.unique(np.asarray(snapped)[...,3])),{0,255})
        self.assertEqual(sprites.pixel_snap(Image.new("RGBA",(1,1),"red"),16).size,(1,1))

    def test_registration_no_clipping_or_blank_loss(self):
        frames = []
        for dx,dy in [(0,8),(14,12),(2,0),(6,17)]:
            image = Image.new("RGBA",(61,70))
            ImageDraw.Draw(image).ellipse((dx,dy,dx+46,dy+50),"#a5b24f")
            frames.append(image)
        frames.insert(2,Image.new("RGBA",(61,70)))
        for method in ("feet","center"):
            result,pivot = sprites.align_frames(frames,method)
            self.assertIsNone(result[2].getbbox())
            for source,img in zip(frames,result):
                self.assertEqual(np.asarray(img)[...,3].sum(),np.asarray(source)[...,3].sum())
                if source.getbbox():
                    self.assertEqual(sprites.anchor(img,method),tuple(pivot))
        with self.assertRaises(Problem):
            sprites.align_frames([frames[2]],"feet")

    def test_atlas_coordinates_round_trip(self):
        frames,pivot = sprites.align_frames([fox(i) for i in range(11)],"feet")
        meta = sprites.atlas(frames,pivot,Sprite(columns=4,padding=3),self.dir)
        self.assertEqual(meta["rows"],3)
        with Image.open(self.dir/meta["image"]) as sheet:
            for engine in ("godot","unity","rpgmaker"):
                data = json.loads((self.dir/(engine+".json")).read_text(encoding="utf-8"))
                self.assertEqual(len(data["frames"]),len(frames))
                for entry,expected in zip(data["frames"],frames):
                    if engine=="godot":
                        x,y,w,h = entry["region"]
                    elif engine=="unity":
                        rect = entry["rect"]
                        x,w,h = rect["x"],rect["width"],rect["height"]
                        y = sheet.height-h-rect["y"]
                        self.assertAlmostEqual(entry["pivot"]["y"],1-pivot[1]/h)
                    else:
                        x,y,w,h = (entry[k] for k in ("sx","sy","sw","sh"))
                    actual = sheet.crop((x,y,x+w,y+h))
                    np.testing.assert_array_equal(np.asarray(expected),np.asarray(actual))
            self.assertEqual(sheet.getpixel((0,0))[3],0)

    def test_character_layout(self):
        opts = Sprite(character=True)
        with self.assertRaises(Problem):
            sprites.layout(11,opts)
        frames,pivot = sprites.align_frames([fox(i) for i in range(12)],"center")
        result = sprites.atlas(frames,pivot,opts,self.dir)
        self.assertEqual((result["columns"],result["rows"],result["padding"]),(3,4,0))
        self.assertTrue((self.dir/"$Character.png").is_file())
        info = json.loads((self.dir/"rpgmaker.json").read_text())
        self.assertEqual([item["direction"] for item in info["frames"]],[2,2,2,4,4,4,6,6,6,8,8,8])
