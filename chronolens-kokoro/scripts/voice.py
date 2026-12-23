"""Kokoro v1.1 Chinese male narration and timing for ChronoLens."""
from pathlib import Path
import json, hashlib, threading
import numpy as np

import sherpa_onnx as so
import lameenc
RATE=24000
_engine_lock=threading.Lock()
PRON={'万俟卨':'莫其谢','兀术':'务竹','秦桧':'秦惠','郾城':'偃城','颍昌':'颖昌','虢州':'国州','牛皋':'牛高','完颜宗弼':'完颜宗毕','一一〇':'一一零','〇':'零','汴京':'汴京','鄂州':'鄂州','率军':'帅军','率领':'帅领','主将':'主将','奏章':'奏章'}
def load_model(path):
 global engine
 f=lambda x:str(Path(path,x))
 model=so.OfflineTtsKokoroModelConfig(model=f('model.int8.onnx'),voices=f('voices.bin'),tokens=f('tokens.txt'),lexicon=f('lexicon-zh.txt'))
 config=so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(kokoro=model,num_threads=2),max_num_sentences=1,silence_scale=.58)
 if not config.validate(): raise ValueError('Check Kokoro v1.1 model files')
 engine=so.OfflineTts(config)
def speak_text(text):
 for old,new in PRON.items():text=text.replace(old,new)
 return text
def render(task):
 seg,sid,speed,dest=task
 text=speak_text(seg["text"])
 key=hashlib.sha256(f'kokoro-1.1/zh/{sid}/{speed}/v1/{text}'.encode()).hexdigest()[:18]
 filename=dest/(seg['id']+'-'+key+'.npy')
 bundled=Path(__file__).resolve().parents[1]/"assets"/"cache"/filename.name
 if bundled.is_file():return bundled
 if not filename.is_file():
  with _engine_lock:
   if "engine" not in globals():load_model(Path(__file__).resolve().parents[1]/"assets"/"model")
   a=engine.generate(text.replace('《','').replace('》',''),sid=sid,speed=speed)
  if a.sample_rate!=RATE or len(a.samples)<=1200:raise ValueError(seg['id']+' 合成失败')
  np.save(filename,np.array(a.samples,dtype=np.float32))
 print(seg['id'],flush=True)
 return filename
def prepare(x):
 # Measure voiced 10 ms frames. Keep leading and trailing consonants and cap overlong gaps.
 size=RATE//100
 rms=np.sqrt(np.mean(x[:len(x)//size*size].reshape(-1,size)**2,axis=1))
 active=np.flatnonzero(rms>max(.001,float(rms.max())*.014))
 if len(active)<10:raise ValueError('Silent or truncated clip')
 x=x.copy()
 end=min(len(x),(active[-1]+10)*size)
 chunks=[]
 for i in reversed(np.where(np.diff(active)>51)[0]):
  stop=(active[i+1]-19)*size
  chunks.insert(0,x[stop:end]);end=(active[i]+25)*size
 chunks.insert(0,x[max(0,(active[0]-6)*size):end])
 v=np.concatenate(chunks)
 v*=min(3,.115/np.sqrt(np.mean(rms[active]**2)),.93/max(.01,np.max(abs(v))))
 fade=np.linspace(0,1,180)
 v[:180]*=fade;v[-180:]*=fade[::-1]
 return v
def encode(file,a):
 encoder=lameenc.Encoder()
 encoder.set_bit_rate(96);encoder.set_in_sample_rate(RATE);encoder.set_channels(1);encoder.set_quality(2)
 file.write_bytes(encoder.encode(np.int16(np.clip(a,-1,1)*32767).tobytes())+encoder.flush())
def build(s,clips,dest):
 rows=[r for a in s['acts'] for r in a['narrationSegments']]
 ends={a['narrationSegments'][-1]['id'] for a in s['acts']}
 weights=[1.85 if r['id'] in ends else 1.45 if r['text'][-1] in '？?' else 1 for r in rows]
 total=s['meta']['durationMs']
 # Fine-tune pacing by up to 3% before assigning the remaining time to pauses.
 factor=min(1.03,max(.97,(total-1000*sum(weights))*24/sum(map(len,clips))))
 if abs(factor-1)>.002:
  from scipy.signal import resample_poly
  clips=[resample_poly(c,round(factor*1000),1000) for c in clips]
 ms=[int(np.ceil(len(c)/24)) for c in clips]
 extra=total-sum(ms)
 print('Speech seconds',sum(ms)/1000,'available pause seconds',extra/1000,flush=True)
 if extra<len(rows)*140 or extra>len(rows)*2050:raise ValueError(f"Adjust --speed by a factor near {sum(ms)/(total-sum(weights)*700):.3f} and retry")
 t=0;pcm=[];spans=[]
 for i,(r,clip,spoken,weight) in enumerate(zip(rows,clips,ms,weights)):
  duration=spoken+round(weight*extra/sum(weights)) if i<len(rows)-1 else total-t
  r['durationMs']=duration
  pcm.append(np.pad(clip,(0,24*duration-len(clip))))
  spans.append([r['id'],t,duration,spoken]);t+=duration
 assert t==total
 dest.mkdir(exist_ok=True,parents=True)
 encode(dest/'narration.mp3',np.concatenate(pcm))
 demo=[v for v,r in zip(pcm,rows) if r['id'] in ['seg_3_1','seg_3_2','seg_3_3']]
 if demo:encode(dest/'preview.mp3',np.concatenate(demo))
 (dest/'lesson.json').write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding='utf8')
 (dest/'timings.json').write_text(json.dumps(spans,indent=2),encoding='utf8')
