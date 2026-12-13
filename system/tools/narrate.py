"""Regenerate offline Mandarin clips on macOS. Only the generated files ship to browsers."""
import json
import subprocess
import tempfile
from pathlib import Path

web = Path(__file__).resolve().parents[1] / "web"
dest = web / "public/audio"
dest.mkdir(exist_ok=True)
lesson = json.loads((web / "public/data/yuefei.json").read_text())
poems = json.loads((web / "src/verse.json").read_text())["poems"]
def run(*args):
    return subprocess.check_output([str(a) for a in args])
def length(path):
    return float(run("ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",path))

def make(name, txt, limit=None):
    speech=txt.replace("兀术","乌竹").replace("秦桧","秦会").replace("三更","三庚").replace("背嵬","背围")
    with tempfile.TemporaryDirectory() as tmp:
        wav=Path(tmp)/"voice.aiff"
        run("say","-v","Tingting","-r",157 if limit else 137,"-o",wav,speech)
        speed=max(1,length(wav)/(limit-.5)) if limit else 1
        target=dest/(name+".m4a")
        run("ffmpeg","-v","error","-y","-i",wav,"-af",f"atempo={speed},highpass=f=75,loudnorm=I=-17:TP=-2:LRA=8",
            "-ar",44100,"-c:a","aac","-b:a","112k","-movflags","+faststart",target)
        seconds=length(target)
        assert seconds>0.5 and (not limit or seconds<=limit),name
        print(name,round(seconds,2),limit)
for i,act in enumerate(lesson["acts"]):
    beats=act["beats"]
    for j,b in enumerate(beats):
        make(f"{i}-{j}",b["say"],beats[j+1]["t"]-b["t"] if j+1<len(beats) else 9)
for i,p in enumerate(poems):
    make(f"poem-{i}","".join(p["lines"]))
