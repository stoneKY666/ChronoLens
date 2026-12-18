"""Bundle a compiled lesson into the single-file ChronoLens demo HTML.

The template under histfig/assets/course is never modified in place: each build
copies it to a temporary directory, applies small text patches (generic labels,
optional audio, SVG name avatars), then runs the existing compile.cjs/bundle.cjs.
"""
from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
TEMPLATE = SKILL / "assets" / "course"
REPO = SKILL.parent
KOKORO_ROOT = REPO / "chronolens-kokoro"


class BundleError(RuntimeError):
    pass


def _replace(src: str, old: str, new: str, where: str) -> str:
    if old not in src:
        raise BundleError(f"模板文件 {where} 中找不到预期文本：{old[:40]}")
    return src.replace(old, new)


def avatar_sheet(people: list[dict]) -> str:
    palette = ["#195950", "#7a5c2e", "#3d5a80", "#8a3b2c", "#4a6b4a", "#5c4b7a", "#7a3f5c", "#355e6b", "#6b5a2e"]
    cells = []
    for i in range(9):
        x, y = (i % 3) * 100, (i // 3) * 100
        if i < len(people):
            name = str(people[i].get("name") or "")
            ch = name[0] if name else "?"
            bg = palette[i % len(palette)]
        else:
            ch, bg = "史", "#8a877d"
        cells.append(
            f'<g transform="translate({x},{y})"><rect width="100" height="100" fill="{bg}"/>'
            f'<circle cx="50" cy="50" r="40" fill="#fffaf0" fill-opacity=".12"/>'
            f'<text x="50" y="55" text-anchor="middle" dominant-baseline="middle" '
            f'font-family="KaiTi,STKaiti,STSong,SimSun,serif" font-size="46" fill="#fff8e7">'
            f'{html.escape(ch)}</text></g>'
        )
    return '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="300" viewBox="0 0 300 300">' + "".join(cells) + "</svg>"


def patch_index(src: str, ui: dict) -> str:
    e = lambda s: html.escape(str(s))
    m = ui["mapLegend"]
    t = ui["timelineLegend"]
    n = ui["networkLegend"]
    src = _replace(src, '<h2 data-icon="map">北伐足迹舆图</h2>', f'<h2 data-icon="map">{e(ui["mapTitle"])}</h2>', "index.html")
    src = _replace(src, '<span class="arrow blue">北伐推进</span>', f'<span class="arrow blue">{e(m[0])}</span>', "index.html")
    src = _replace(src, '<span class="arrow orange">奉诏班师</span>', f'<span class="arrow orange">{e(m[1])}</span>', "index.html")
    src = _replace(src, '<span class="line gray">早年足迹</span>', f'<span class="line gray">{e(m[2])}</span>', "index.html")
    src = _replace(src, '<span class="pulse">遇害地</span>', f'<span class="pulse">{e(m[3])}</span>', "index.html")
    src = _replace(src, '<h2 data-icon="trend">生平与战局</h2>', f'<h2 data-icon="trend">{e(ui["timelineTitle"])}</h2>', "index.html")
    src = _replace(src, '<span class="dot gray">早年</span>', f'<span class="dot gray">{e(t[0])}</span>', "index.html")
    src = _replace(src, '<span class="dot blue">战功升迁</span>', f'<span class="dot blue">{e(t[1])}</span>', "index.html")
    src = _replace(src, '<span class="dot green">军纪文化</span>', f'<span class="dot green">{e(t[2])}</span>', "index.html")
    src = _replace(src, '<span class="dot orange">危机变故</span>', f'<span class="dot orange">{e(t[3])}</span>', "index.html")
    src = _replace(src, '<span class="line green">恩师伯乐</span>', f'<span class="line green">{e(n[0])}</span>', "index.html")
    src = _replace(src, '<span class="line blue">亲属同袍</span>', f'<span class="line blue">{e(n[1])}</span>', "index.html")
    src = _replace(src, '<span class="line orange">君臣政敌</span>', f'<span class="line orange">{e(n[2])}</span>', "index.html")
    src = _replace(src, "CBDB 出处 ↗", e(ui["sourceLabel"]), "index.html")
    return src


def patch_app(src: str, ui: dict, has_audio: bool) -> str:
    q = json.dumps
    src = _replace(src, "'战功与官阶指数'", q(ui["indexLabel"]), "app.js")
    src = _replace(
        src, "w<500?'分段年轴':'分段年轴  ·  1127 年后展开'",
        f"w<500?'分段年轴':{q(ui['axisNote'])}", "app.js",
    )
    src = _replace(src, "头像为 AI 插画。传记的朱仙镇记述与后世风波亭故事均作了来源区分。", "头像为姓名首字示意。", "app.js")
    src = _replace(
        src, '<a href="${M.sourceUrl}" target="_blank">《宋史·岳飞传》</a>',
        '<a href="${M.sourceUrl}" target="_blank">${M.source}</a>', "app.js",
    )
    src = _replace(src, "地貌为现代地形，黄河南流、宋金分界和足迹为教学示意。", "地貌为现代地形，足迹与路线为教学示意。", "app.js")
    if not has_audio:
        src = _replace(src, "内置本地合成中文旁白，按段同步播放。", "无本地旁白音频时使用浏览器中文语音合成，按段同步播放。", "app.js")
    src = _replace(
        src, "蓝色实线为北伐，橙色虚线为班师，灰色点线为早期足迹。棕色虚线示意宋金分界。",
        "蓝色实线为主线推进，橙色虚线为回程，灰色点线为早期足迹。", "app.js",
    )
    src = _replace(src, ">CBDB 出处</button>", ">史料出处</button>", "app.js")
    return src


def patch_sandbox(src: str) -> str:
    new, n = re.subn(r"const frontier=\[\[.*?\]\];", "const frontier=[];", src, count=1, flags=re.S)
    if n != 1:
        raise BundleError("sandbox.js 中找不到 frontier 数组")
    return new


def patch_bundle(src: str) -> str:
    old = "const types={'narration.mp3':'audio/mpeg','terrain.webp':'image/webp','portraits.png':'image/png'},assets={};"
    new = ("const types={};for(const [k,mime] of [['narration.mp3','audio/mpeg'],['terrain.webp','image/webp'],"
           "['portraits.png','image/png'],['portraits.svg','image/svg+xml']])if(fs.existsSync(k))types[k]=mime;const assets={};")
    return _replace(src, old, new, "bundle.cjs")


def try_kokoro(lesson: dict, build_dir: Path, speed: float = 0.95, cache_dir=None) -> tuple[bool, str]:
    model_dir = KOKORO_ROOT / "assets" / "model"
    if not (model_dir / "model.int8.onnx").is_file():
        return False, "Kokoro 模型未安装（chronolens-kokoro/assets/model）"
    try:
        import numpy as np  # noqa: F401
        sys.path.insert(0, str(KOKORO_ROOT / "scripts"))
        import voice  # noqa: E402
    except Exception as exc:  # missing sherpa_onnx/numpy/scipy/lameenc
        return False, f"Kokoro 依赖不可用：{exc}"
    try:
        rows = [r for a in lesson["acts"] for r in a["narrationSegments"]]
        clips = []
        with tempfile.TemporaryDirectory() as td:
            cache = Path(cache_dir).expanduser() if cache_dir else Path(td)
            cache.mkdir(parents=True, exist_ok=True)
            for r in rows:
                fn = voice.render((r, 62, speed, cache))
                clips.append(voice.prepare(np.load(fn, allow_pickle=False)))
        voice.build(lesson, clips, build_dir)
        return True, ""
    except Exception as exc:
        return False, f"Kokoro 合成失败：{exc}"


def _run_node(build_dir: Path, script: str) -> None:
    if not shutil.which("node"):
        raise BundleError("打包课件需要 Node.js 18 或以上")
    proc = subprocess.run(["node", script], cwd=build_dir, capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[-800:]
        raise BundleError(f"node {script} 失败：{detail}")


def validate_lesson_file(lesson_path: Path) -> None:
    if not shutil.which("node"):
        raise BundleError("校验课程需要 Node.js 18 或以上")
    proc = subprocess.run(["node", str(TEMPLATE / "validate.cjs"), str(lesson_path)], capture_output=True, text=True)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[-800:]
        raise BundleError(f"课程校验失败：{detail}")


def build_html(lesson: dict, ui: dict, out_dir: str | Path, *, storyboard: dict | None = None,
               prompt_text: str = "", raw_response=None, audio: str = "auto", speed: float = 0.95,
               cache_dir=None) -> dict:
    """Write the output directory. Refuses to overwrite an existing directory."""
    if audio not in ("auto", "tts", "browser"):
        raise BundleError("audio 只能是 auto、tts 或 browser")
    out = Path(out_dir).expanduser().resolve()
    if out.exists():
        raise FileExistsError(f"目标目录已存在，请选用新目录：{out}")
    if not TEMPLATE.is_dir():
        raise BundleError(f"找不到课程模板：{TEMPLATE}")
    warning = ""
    with tempfile.TemporaryDirectory() as td:
        b = Path(td) / "build"
        shutil.copytree(TEMPLATE, b)
        for junk in ("portraits.png", "lesson.json", "lesson.js", "surface.js", "ChronoLens.html"):
            (b / junk).unlink(missing_ok=True)
        (b / "portraits.svg").write_text(avatar_sheet(lesson["socialNetwork"]["nodes"]), encoding="utf-8")

        has_audio = False
        if audio in ("auto", "tts"):
            ok, why = try_kokoro(lesson, b, speed=speed, cache_dir=cache_dir)
            if ok:
                has_audio = True
            elif audio == "tts":
                raise BundleError(why)
            else:
                warning = why
        lesson["meta"]["audio"] = "narration.mp3" if has_audio else ""
        (b / "lesson.json").write_text(json.dumps(lesson, ensure_ascii=False, indent=2), encoding="utf-8")

        (b / "index.html").write_text(patch_index((b / "index.html").read_text(encoding="utf-8"), ui), encoding="utf-8")
        (b / "app.js").write_text(patch_app((b / "app.js").read_text(encoding="utf-8"), ui, has_audio), encoding="utf-8")
        (b / "sandbox.js").write_text(patch_sandbox((b / "sandbox.js").read_text(encoding="utf-8")), encoding="utf-8")
        (b / "bundle.cjs").write_text(patch_bundle((b / "bundle.cjs").read_text(encoding="utf-8")), encoding="utf-8")

        _run_node(b, "compile.cjs")
        _run_node(b, "bundle.cjs")

        out.mkdir(parents=True, exist_ok=False)
        try:
            for name in ("ChronoLens.html", "lesson.json", "timings.json", "preview.mp3"):
                if (b / name).is_file():
                    shutil.copyfile(b / name, out / name)
            if storyboard is not None:
                (out / "storyboard.json").write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
            if prompt_text:
                (out / "prompt.txt").write_text(prompt_text, encoding="utf-8")
            if raw_response is not None:
                (out / "raw-response.json").write_text(json.dumps(raw_response, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            shutil.rmtree(out, ignore_errors=True)
            raise
    result = {
        "out": str(out),
        "html": str(out / "ChronoLens.html"),
        "lesson": str(out / "lesson.json"),
        "audio": "kokoro" if has_audio else "browser-tts",
        "bytes": (out / "ChronoLens.html").stat().st_size,
    }
    if warning:
        result["warning"] = warning
    return result
