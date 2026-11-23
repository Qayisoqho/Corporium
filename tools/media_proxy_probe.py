"""Transcode bounded 10-second compatibility samples, never alter sources."""
import json,time
from fractions import Fraction
from pathlib import Path
import av
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'build/media-lab'
files=sorted(p for p in (ROOT/'test_media').iterdir() if p.is_file())
results=[]
for index in (0,2,3,9):
    start=time.perf_counter(); target=OUT/f'proxy-{index}.mp4'
    with av.open(str(files[index])) as source, av.open(str(target),'w') as dest:
        vin=source.streams.video[0]; ain=source.streams.audio[0]
        video=dest.add_stream('libx264',rate=vin.average_rate or 25)
        video.width=640; video.height=round(vin.height/vin.width*640/2)*2;video.pix_fmt='yuv420p'
        video.options={'preset':'veryfast','crf':'25'}
        video.codec_context.time_base=Fraction(1,90000)
        audio=dest.add_stream('aac',rate=48000); audio.layout='stereo'
        resampler=av.AudioResampler(format='fltp',layout='stereo',rate=48000)
        finished=set(); pending=[]
        for packet in source.demux(vin,ain):
            if packet.stream.type in finished: continue
            for frame in packet.decode():
                if frame.time is not None and frame.time>=10:
                    finished.add(packet.stream.type);break
                if packet.stream.type=='video':
                    timestamp=frame.time
                    frame=frame.reformat(width=video.width,height=video.height,format='yuv420p')
                    frame.pts=round(timestamp*90000);frame.time_base=Fraction(1,90000)
                    pending.append(('video',frame))
                else:
                    for converted in resampler.resample(frame):
                        pending.append(('audio',converted))
            if len(finished)==2:break
        for converted in resampler.resample(None):
            pending.append(('audio',converted))
        last={}
        for kind,frame in sorted(pending,key=lambda x:x[1].time):
            if frame.pts<=last.get(kind,-10**30):continue
            last[kind]=frame.pts
            for encoded in (video if kind=='video' else audio).encode(frame):dest.mux(encoded)
        for stream in (video,audio):
            for encoded in stream.encode(None):dest.mux(encoded)
    result=dict(source=index,seconds=round(time.perf_counter()-start,3),bytes=target.stat().st_size)
    results.append(result);print(result,flush=True)
(OUT/'proxy-build-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
(OUT/'proxy-inventory.json').write_text(json.dumps([dict(id=r['source'],extension='.mp4',duration=10,streams=[dict(type='video',codec='h264'),dict(type='audio',codec='aac')]) for r in results]),encoding='utf-8')
