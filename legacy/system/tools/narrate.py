"""Generate the public lesson's Mandarin clips with edge-tts 7.4.2 and FFmpeg.

Regeneration sends the published narration text to Microsoft. Playback uses static audio.
"""
import asyncio
import json
import subprocess
import tempfile
from pathlib import Path

import edge_tts

WEB = Path(__file__).resolve().parents[1] / "web"
DEST = WEB / "public/audio"


def duration(path):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", path,
    ]))


async def render(folder, name, text, window=None):
    poem = window is None
    voice = "zh-CN-XiaoxiaoNeural" if poem else "zh-CN-YunxiNeural"
    rate = -16 if poem else -8
    speech = text.replace("秦桧", "秦会").replace("桧手书", "会手书").replace("三更", "三庚")
    speech = speech.replace("背嵬", "背围").replace("数十创", "数十疮")
    raw = folder / (name + ".mp3")
    target = folder / (name + ".m4a")
    for attempt in range(5):
        try:
            await asyncio.wait_for(edge_tts.Communicate(speech, voice, rate=f"{rate:+d}%").save(str(raw)), 45)
        except Exception:
            if attempt == 4:
                raise
            await asyncio.sleep(2 ** attempt)
            continue
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", raw,
            "-af", "highpass=f=65,loudnorm=I=-17:TP=-2:LRA=8,adelay=160:all=1,apad=pad_dur=0.14",
            "-ar", "44100", "-ac", "1", "-c:a", "aac", "-b:a", "112k",
            "-movflags", "+faststart", target,
        ], check=True)
        seconds = duration(target)
        if window and seconds > window - .2:
            rate += max(4, round(100 * (seconds / (window - .35) - 1)))
            continue
        if seconds < 1:
            raise ValueError(f"Short clip: {name}")
        print(name, voice, rate, round(seconds, 2), window, flush=True)
        return
    raise ValueError(f"Clip exceeds scene duration: {name}")


async def main():
    lesson = json.loads((WEB / "public/data/yuefei.json").read_text())
    poems = json.loads((WEB / "src/verse.json").read_text())["poems"]
    DEST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WEB) as tmp:
        folder = Path(tmp)
        for i, act in enumerate(lesson["acts"]):
            beats = act["beats"]
            for j, beat in enumerate(beats):
                window = beats[j+1]["t"] - beat["t"] if j+1 < len(beats) else 9
                await render(folder, f"{i}-{j}", beat["say"], window)
        for i, poem in enumerate(poems):
            await render(folder, f"poem-{i}", "".join(poem["lines"]))
        for clip in folder.glob("*.m4a"):
            clip.replace(DEST / clip.name)


if __name__ == "__main__":
    asyncio.run(main())
