from __future__ import annotations

import math
import re
import wave
from pathlib import Path

import numpy as np

from engine.runtime import Problem, Tools, write_json
from engine.settings import Audio

RATE = 48000
SAMPLES_MS = RATE // 1000
MAX_SECONDS = 600


def decode(path: Path, tools: Tools):
    info = tools.inspect(path,"a")
    channels = min(2,info.get("channels",2))
    if info["duration"] > MAX_SECONDS+0.1:
        raise Problem("音频时长上限为 10 分钟", "Audio duration exceeds 10 minutes.")
    data,_ = tools.run(["-protocol_whitelist","file,pipe","-i",path,"-map","0:a:0","-vn","-ac",channels,
                        "-ar",RATE,"-t",MAX_SECONDS+0.1,"-f","f32le","pipe:1"])
    samples = np.frombuffer(data,dtype="<f4").reshape(-1,channels)
    if not len(samples) or len(samples) > MAX_SECONDS*RATE or not np.isfinite(samples).all():
        raise Problem("音轨无有效数据或超过 10 分钟", "Empty, invalid or overlong audio stream.")
    return samples


def pcm_input(samples):
    return ["-f","f32le","-ac",samples.shape[1],"-ar",RATE,"-i","pipe:0"]


def trim_start(samples, threshold, lead):
    # A threshold of zero is exact digital silence. Test every channel, never a mono downmix.
    block = RATE*5
    for offset in range(0,len(samples),block):
        mask = np.any(np.abs(samples[offset:offset+block]) > threshold/32768,axis=1)
        if mask.any():
            start = max(0,offset + int(mask.argmax()) - lead*SAMPLES_MS)
            return samples[start:],start
    raise Problem("整段音频低于阈值，请调低阈值或关闭裁切", "No signal above threshold. Lower it or disable trimming.")


def normalize(samples, opts: Audio, tools: Tools):
    peak = float(np.max(np.abs(samples)))
    if peak == 0:
        return samples, dict(unit="dBFS",before=None,after=None,gain=0,limited=False)
    peak_db = 20*math.log10(peak)
    measured = None
    if len(samples) >= int(RATE*0.4):
        _,log = tools.run([*pcm_input(samples),"-af","ebur128=peak=true:framelog=verbose","-f","null","-"],
                          log="info",data=samples.tobytes())
        loud = re.findall(r"\bI:\s+(-?[\d.]+)\s+LUFS",log)
        peaks = re.findall(r"Peak:\s+(-?[\d.]+)\s+dBFS",log)
        if loud and float(loud[-1]) > -70:
            measured = float(loud[-1])
        if peaks:
            peak_db = max(peak_db,float(peaks[-1]))
    if measured is None:
        # Clips shorter than an EBU R128 block have no gated integrated measurement.
        measured = 10*math.log10(max(1e-20,float(np.mean(np.square(samples),dtype=np.float64))))
        unit = "RMS dBFS"
    else:
        unit = "LUFS"
    requested = opts.loudness-measured
    gain = min(requested,-1-peak_db) if opts.normalize else 0
    result = samples * np.float32(10**(gain/20)) if gain else samples
    return result, dict(unit=unit,before=round(measured,2),gain=round(gain,2),
                        after=round(measured+gain,2),limited=bool(opts.normalize and gain < requested-0.01))


def variant(samples, opts: Audio, index: int, tools: Tools):
    if not index:
        return samples, {"semitones":0, "lowpassHz":None}
    if index > opts.variants:
        raise Problem("变体索引超出范围", "Variant index is outside the selected range.")
    position = (index-1)/(opts.variants-1) if opts.variants>1 else 1.0
    shift = (2*position-1)*opts.pitch
    cutoff = round(opts.cutoff*(0.48+position*0.52))
    altered_rate = round(RATE*2**(shift/12))
    filter_chain = f"asetrate={altered_rate},aresample={RATE},lowpass=f={cutoff}:p=2"
    data,_ = tools.run([*pcm_input(samples),"-af",filter_chain,"-f","f32le","pipe:1"],data=samples.tobytes())
    result = np.frombuffer(data,dtype="<f4").reshape(-1,samples.shape[1])
    if not len(result):
        raise Problem("音效过短，无法变调", "The sound is too short for pitch conversion.")
    return result, {"semitones":round(shift,3), "lowpassHz":cutoff}


def crossings(signal, first, last, goal):
    start = max(1,first)
    stop = min(len(signal)-1,last)
    if stop < start:
        return [goal]
    a,b = signal[start-1:stop],signal[start:stop+1]
    locations = np.flatnonzero((a<0) != (b<0))+start
    if not len(locations):
        return [goal]
    nearest = locations[np.argsort(np.abs(locations-goal))[:10]]
    return [int(i) for i in nearest]


def loop(samples, opts: Audio):
    begin = opts.start_ms*SAMPLES_MS
    finish = opts.end_ms*SAMPLES_MS if opts.end_ms else len(samples)
    if finish > len(samples)+SAMPLES_MS or finish <= begin or begin >= len(samples):
        raise Problem("请检查循环起止时间", "Check loop start and end times.")
    clip = samples[begin:finish]
    if len(clip) < SAMPLES_MS*20:
        raise Problem("循环段至少需要 20 毫秒", "The loop must be at least 20 ms.")
    overlap = min(opts.fade_ms*SAMPLES_MS,len(clip)//3)
    span = min(12*SAMPLES_MS,len(clip)//12)
    # Use a shared shift for stereo. Anti-phase channels may sum to silence.
    energy = np.max(np.abs(np.concatenate((clip[:overlap],clip[-overlap:]))),axis=0)
    signal = clip[:,int(energy.argmax())]
    starts = crossings(signal,1,span,0)
    ends = crossings(signal,len(clip)-span,len(clip)-1,len(clip))
    # Match the start of the tail overlap with the start of the head. Endpoint crossings
    # alone miss coherent phases when the fade is a fractional number of cycles.
    target = len(clip)-overlap
    tail_crossings = crossings(signal,target-span,target,target)
    ends = list(dict.fromkeys(ends+[i+overlap for i in tail_crossings]))
    stride = max(1,overlap//2048)
    best = -math.inf
    start,end,corr = 0,len(clip),0
    for a in starts:
        head = clip[a:a+overlap:stride].ravel()
        head_norm = float(np.linalg.norm(head))
        for b in ends:
            tail = clip[b-overlap:b:stride].ravel()
            norm = head_norm*float(np.linalg.norm(tail))
            similarity = float(np.dot(head,tail))/norm if norm>1e-10 else 0
            score = similarity-0.025*(a+len(clip)-b)/span
            if score > best:
                best,start,end,corr = score,a,b,similarity
    selected = clip[start:end]
    mix = (0.5-0.5*np.cos(np.linspace(0,math.pi,overlap,dtype=np.float32)))[:,None]
    # Raised cosine has zero slope at both splice points. Compensate uncorrelated material.
    power = np.sqrt(1-2*(1-np.clip(corr,0,1))*mix*(1-mix)).astype(np.float32)
    bridge = (selected[-overlap:]*(1-mix)+selected[:overlap]*mix)/power
    result = np.concatenate((selected[overlap:-overlap],bridge))
    # Rotate near a zero crossing so the WAV begins quietly even outside a looping player.
    dominant = result[:,int(energy.argmax())]
    points = crossings(dominant,1,span,0)
    pos = min(points,key=lambda i:abs(float(dominant[i]))+abs(float(dominant[i-1])))
    if pos:
        result = np.roll(result,-pos,axis=0)
    return result,dict(startSample=begin+start,endSample=begin+end,crossfadeSamples=overlap,
                       rotation=pos,correlation=round(corr,5),loopStart=0,loopLength=len(result))


def save_wav(path: Path, samples):
    with wave.open(str(path),"wb") as stream:
        stream.setnchannels(samples.shape[1])
        stream.setsampwidth(2)
        stream.setframerate(RATE)
        for offset in range(0,len(samples),RATE*10):
            chunk = samples[offset:offset+RATE*10]
            stream.writeframesraw(np.clip(np.rint(chunk*32768),-32768,32767).astype("<i2").tobytes())


def save_ogg(path: Path, samples, looped, tools: Tools):
    tags = ["-metadata","LOOPSTART=0","-metadata",f"LOOPLENGTH={len(samples)}"] if looped else []
    tools.run([*pcm_input(samples),"-c:a","libvorbis","-q:a",6,*tags,path],data=samples.tobytes())


def waveform(samples, bins=1000):
    step = max(1,math.ceil(len(samples)/bins))
    # Never fold to mono; retain short transients and opposite-phase channels.
    positions = np.arange(0,len(samples),step)
    peak = np.maximum.reduceat(np.abs(samples).max(axis=1),positions)
    return [round(float(num),4) for num in peak]


def render(path: Path, opts: Audio, out: Path, tools: Tools, preview_variant: int | None = None, original=False):
    decoded = decode(path,tools)
    samples = decoded
    trimmed = 0
    loop_meta = None
    if not original:
        if opts.mode == "bgm":
            samples,loop_meta = loop(decoded,opts)
        elif opts.trim:
            samples,trimmed = trim_start(decoded,opts.threshold,opts.lead)
    count = opts.variants if opts.mode == "sfx" and not original else 0
    indices = [preview_variant] if preview_variant is not None else range(count+1)
    items = []
    for i in indices:
        tools.check()
        if i > count:
            raise Problem("请选择已有变体", "Select an available variant.")
        result,settings = variant(samples,opts,i,tools)
        settings_for_gain = opts.model_copy(update={"normalize":False}) if original else opts
        result,meter = normalize(result,settings_for_gain,tools)
        stem = ("loop" if opts.mode == "bgm" else "sfx") if not i else f"variant_{i:02d}"
        meta = dict(name=stem, rate=RATE, channels=result.shape[1],samples=len(result),sourceSamples=len(decoded),
                    duration=len(result)/RATE,trimSamples=trimmed,trimMs=round(trimmed/SAMPLES_MS,4),
                    meter=meter,loop=loop_meta,**settings)
        if preview_variant is not None:
            save_wav(out/"preview.wav",result)
            return dict(**meta,waveform=waveform(result),file="preview.wav")
        if "wav" in opts.formats:
            save_wav(out/(stem+".wav"),result)
        if "ogg" in opts.formats:
            save_ogg(out/(stem+".ogg"),result,opts.mode=="bgm",tools)
        items.append(meta)
    write_json(out/"audio.json",dict(source=path.name,settings=opts.model_dump(),items=items))
    return {"count":len(items)}
