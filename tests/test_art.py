import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

from engine import art
from engine.demo import ground,panel
from engine.runtime import ROOT, Problem,Tools
from engine.settings import Art


class TestArt(unittest.TestCase):
    def test_opposite_edges_and_height_normals(self):
        for image in (ground(),ground().resize((127,97)),ground().resize((4,5))):
            opts = Art(blend=31)
            tile = art.seamless(image,opts.blend)
            height,normal = art.maps(tile,opts)
            self.assertEqual(height.mode,"L")
            self.assertEqual(normal.mode,"RGB")
            for output in (tile,height,normal):
                data = np.asarray(output)
                self.assertTrue(np.array_equal(data[0],data[-1]))
                self.assertTrue(np.array_equal(data[:,0],data[:,-1]))
            self.assertEqual(tile.size,image.size)
            self.assertGreater(np.std(np.asarray(tile)[:,:,:3]),4)
        flat = Image.new("RGBA",(16,17),"#7f7f7f")
        self.assertEqual(art.maps(flat,Art())[1].getpixel((2,2)),(128,128,255))

    def test_no_blend_and_normal_orientation(self):
        source = ground()
        self.assertEqual(source.tobytes(),art.seamless(source,0).tobytes())
        a = np.asarray(art.maps(source,Art(blend=0))[1]).astype(float)
        b = np.asarray(art.maps(source,Art(blend=0,invert_y=True))[1]).astype(float)
        self.assertTrue(np.array_equal(a[:,:,[0,2]],b[:,:,[0,2]]))
        self.assertLessEqual(float(np.max(np.abs(a[:,:,1]+b[:,:,1]-255))),1)

    def test_transparency_and_empty_rejection(self):
        image = Image.new("RGBA",(15,24),(75,100,143,0))
        result = art.seamless(image,13)
        self.assertFalse(np.asarray(result).any())
        with self.assertRaises(Problem):
            art.icon(image,Art(mode="icon"))
        with self.assertRaises(Problem):
            art.seamless(image.resize((3,8)),11)

    def test_reference_lines(self):
        src = Image.new("RGBA",(134,180))
        ImageDraw.Draw(src).rectangle((40,2,100,146),"red")
        for ref,pos in [("top",10),("middle",50),("feet",90)]:
            opts = Art(width=260,height=480,reference=ref,guide=pos,center=35)
            image,info = art.portrait(src,opts)
            left,top,right,bottom = image.getbbox()
            self.assertLessEqual(abs((right+left)/2-info["center"]),0.5)
            actual = dict(top=top,middle=(bottom+top)//2,feet=bottom)[ref]
            self.assertEqual(actual,info["guide"])
        with self.assertRaises(Problem):
            art.portrait(src,Art(reference="top",guide=100))

    def test_icon_padding_batch(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"qa") as folder:
            dest = Path(folder)
            paths = sorted((ROOT/"build"/"starter"/"Jewels").glob("*.png"))
            art.render(paths,Art(mode="icon",size=180,margin=15),dest,Tools())
            entries = json.loads((dest/"art.json").read_text())["items"]
            self.assertEqual(len(entries),3)
            for item in entries:
                with Image.open(dest/item["directory"]/"icon.png") as img:
                    self.assertEqual(img.size,(180,180))
                    x,y,right,bottom = img.getbbox()
                    self.assertEqual(min(x,y,180-right,180-bottom),27)
                    self.assertLessEqual(abs(x+right-180),1)
                    self.assertLessEqual(abs(y+bottom-180),1)

    def test_nine_slice_asymmetric_edges(self):
        image = panel()
        opts = Art(left=16,top=15,right=17,bottom=14,stretch_w=334,stretch_h=218)
        out,metadata = art.nine_slice(image,opts)
        self.assertEqual(metadata["borders"],[16,15,17,14])
        self.assertEqual(out.size,(334,218))
        for x,y,w,h in [(0,0,16,15),(-17,0,17,15),(0,-14,16,14),(-17,-14,17,14)]:
            def corner(pic):
                a,b = x%pic.width,y%pic.height
                return pic.crop((a,b,a+w,b+h)).tobytes()
            self.assertEqual(corner(image),corner(out))
        zero = Art(left=0,top=0,right=0,bottom=0,stretch_w=100,stretch_h=54)
        self.assertEqual(art.nine_slice(image,zero)[0].size,(100,54))
        with self.assertRaises(Problem):
            art.nine_slice(image,Art(stretch_h=24))
