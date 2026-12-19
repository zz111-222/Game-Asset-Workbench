import json
import math
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from engine import audio
from engine.runtime import ROOT, Problem,Tools
from engine.settings import Audio

RATE = audio.RATE


class TestAudio(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/"qa")
        self.dest = Path(self.temp.name)
        self.media = ROOT/"build"/"starter"
        self.tools = Tools()

    def tearDown(self):
        self.tools.stop()
        self.temp.cleanup()

    def test_zero_and_nonzero_thresholds(self):
        samples = np.zeros((RATE*6,2),np.float32)
        samples[5*RATE+61,1] = -1/32768
        samples[5*RATE+400] = 0.01
        exact,index = audio.trim_start(samples,0,0)
        self.assertEqual(index,5*RATE+61)
        self.assertEqual(exact[0,1],-1/32768)
        _,index = audio.trim_start(samples,1,5)
        self.assertEqual(index,5*RATE+400-5*48)
        with self.assertRaises(Problem):
            audio.trim_start(samples,600,0)
        with self.assertRaises(Problem):
            audio.trim_start(np.zeros((1000,2)),0,0)

    def test_level_fallback_true_peak_and_silence(self):
        t = np.arange(7200)/RATE
        short = (0.02*np.sin(math.tau*220*t)).astype(np.float32)[:,None]
        leveled,meter = audio.normalize(short,Audio(),self.tools)
        self.assertEqual(meter["unit"],"RMS dBFS")
        self.assertAlmostEqual(20*math.log10(float(np.sqrt(np.mean(leveled**2)))),-16,places=3)
        silent,meter = audio.normalize(short*0,Audio(),self.tools)
        self.assertTrue(np.isfinite(silent).all())
        self.assertIsNone(meter["after"])
        impulse = np.zeros_like(short)
        impulse[250] = 1
        result,meter = audio.normalize(impulse,Audio(loudness=-10),self.tools)
        self.assertTrue(meter["limited"])
        self.assertLessEqual(float(result.max()),10**(-1/20)+1e-6)

    def test_sfx_export_loudness_and_variants(self):
        source = self.media/"Star Pickup.wav"
        opts = Audio(variants=3)
        audio.render(source,opts,self.dest,self.tools)
        data = json.loads((self.dest/"audio.json").read_text())
        self.assertEqual(len(data["items"]),4)
        base = data["items"][0]
        self.assertEqual(base["trimSamples"],8641)
        self.assertEqual(base["samples"],47999)
        self.assertEqual([m["semitones"] for m in data["items"]],[0,-3,0,3])
        self.assertEqual(len({m["lowpassHz"] for m in data["items"]}),4)
        unique = set()
        for item in data["items"]:
            wav,ogg = (self.dest/(item["name"]+ext) for ext in (".wav",".ogg"))
            with wave.open(str(wav)) as result:
                self.assertEqual(result.getframerate(),RATE)
                self.assertEqual(result.getsampwidth(),2)
                self.assertEqual(result.getnframes(),item["samples"])
                unique.add(result.readframes(2048))
            original = audio.decode(wav,self.tools)
            compressed = audio.decode(ogg,self.tools)
            self.assertLessEqual(abs(len(compressed)-len(original)),256)
            _,meter = audio.normalize(original,Audio(normalize=False),self.tools)
            self.assertEqual(meter["unit"],"LUFS")
            self.assertAlmostEqual(meter["before"],-16,delta=0.25)
        self.assertEqual(len(unique),4)

    def test_pitch_filter_and_preview_consistency(self):
        t = np.arange(RATE)/RATE
        sine = np.sin(math.tau*440*t).astype(np.float32)[:,None]
        pitched,_ = audio.variant(sine,Audio(variants=1,pitch=12),1,self.tools)
        self.assertAlmostEqual(np.abs(np.fft.rfft(pitched[:,0])).argmax()*RATE/len(pitched),880,delta=2)
        treble = np.sin(math.tau*14000*t).astype(np.float32)[:,None]
        filtered,_ = audio.variant(treble,Audio(pitch=0,variants=1,cutoff=900),1,self.tools)
        self.assertLess(np.sqrt(np.mean(filtered**2)),0.02)
        path = self.media/"Stone Hit.wav"
        opts = Audio(variants=1,formats=["wav"])
        audio.render(path,opts,self.dest,self.tools,preview_variant=1)
        audio.render(path,opts,self.dest,self.tools)
        self.assertEqual((self.dest/"preview.wav").read_bytes(),(self.dest/"variant_01.wav").read_bytes())
        self.assertFalse((self.dest/"sfx.ogg").exists())

    def test_bgm_loop_samples_and_tags(self):
        source = self.media/"Lantern Grove.wav"
        audio.render(source,Audio(mode="bgm",fade_ms=140),self.dest,self.tools)
        row = json.loads((self.dest/"audio.json").read_text())["items"][0]
        loop = row["loop"]
        self.assertEqual(loop["crossfadeSamples"],6720)
        self.assertEqual(loop["endSample"]-loop["startSample"]-loop["crossfadeSamples"],loop["loopLength"])
        self.assertGreater(loop["correlation"],0)
        for ext in ["wav","ogg"]:
            target = self.dest/("loop."+ext)
            data = audio.decode(target,self.tools)
            self.assertEqual(data.shape,(loop["loopLength"],2))
            step = np.abs(data[0]-data[-1]).max()
            self.assertLess(step,np.percentile(np.abs(np.diff(data,axis=0)),99))
            self.assertLess(np.abs(data[0]).min(),0.015)
            if ext=="ogg":
                tags = self.tools.inspect(target,"a")["tags"]
                self.assertEqual(int(tags["LOOPLENGTH"]),len(data))
                self.assertEqual(tags["LOOPSTART"],"0")
        wav = audio.decode(self.dest/"loop.wav",self.tools)
        _,meter = audio.normalize(wav,Audio(normalize=False),self.tools)
        self.assertAlmostEqual(meter["before"],-16,delta=0.25)

    def test_phase_and_short_clips(self):
        t = np.arange(RATE)/RATE
        tone = np.sin(math.tau*337*t+0.64).astype(np.float32)
        stereo = np.stack([tone,-tone],axis=1)
        result,meta = audio.loop(stereo,Audio(mode="bgm",start_ms=33,end_ms=825,fade_ms=90))
        self.assertLess(np.abs(result[0]-result[-1]).max(),0.055)
        self.assertGreater(meta["correlation"],0.94)
        np.testing.assert_allclose(result[:,0],-result[:,1],atol=1e-6)
        self.assertGreaterEqual(meta["startSample"],33*48)
        self.assertLessEqual(meta["endSample"],825*48)
        short = np.zeros((1100,2),np.float32)
        result,meta = audio.loop(short,Audio(mode="bgm",fade_ms=3000))
        self.assertTrue(np.isfinite(result).all())
        self.assertLessEqual(meta["crossfadeSamples"],1100//3)
        with self.assertRaises(Problem):
            audio.loop(short[:900],Audio(mode="bgm"))
        with self.assertRaises(Problem):
            audio.loop(stereo,Audio(mode="bgm",start_ms=200,end_ms=180))
