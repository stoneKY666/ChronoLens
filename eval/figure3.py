"""图 3：新旧版本五项得分的哑铃图。用法 python figure3.py data.json out.png
data.json: [{"name","n","old","new","ci":[lo,hi]}]，数值取自 results/对比.json"""
import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
have = {f.name for f in fm.fontManager.ttflist}
for n in ["Microsoft YaHei", "Hiragino Sans GB", "PingFang HK", "STHeiti", "Heiti TC", "Arial Unicode MS"]:
    if n in have: plt.rcParams["font.family"] = [n, "DejaVu Sans"]; break   # DejaVu supplies glyphs the CJK font lacks (− minus)
plt.rcParams["axes.unicode_minus"] = False
# Bold numbers: Hiragino Sans GB has one weight only, so use Hiragino Sans W6 (digits, signs) for the bold figures when present.
_w6 = [f.fname for f in fm.fontManager.ttflist if f.name == "Hiragino Sans" and f.weight == 600]
def bold(size): return dict(fontproperties=fm.FontProperties(fname=_w6[0], size=size)) if _w6 else dict(fontsize=size, fontweight="bold")
rows = json.load(open(sys.argv[1], encoding="utf-8"))
INK, MUTE, GRID, OLD, NEW = "#172E33", "#5B6F72", "#DDE5E4", "#829392", "#15564E"
fig, ax = plt.subplots(figsize=(7.2, 2.4), dpi=300)
fig.subplots_adjust(left=.185, right=.70, top=.86, bottom=.12)
n = len(rows); T = ax.get_yaxis_transform()
for i, r in enumerate(rows):
    y = n - 1 - i; a, b = r["old"], r["new"]; s = 1 if b >= a else -1
    ax.plot([a, b], [y, y], color=NEW, lw=2, alpha=.28, solid_capstyle="round", zorder=2)
    ax.scatter([a], [y], s=62, color=OLD, edgecolor="white", lw=1.4, zorder=3)
    ax.scatter([b], [y], s=62, color=NEW, edgecolor="white", lw=1.4, zorder=4)
    ax.text(a - .028*s, y, f"{a:.2f}", ha="right" if s > 0 else "left", va="center", fontsize=8, color=MUTE)
    ax.text(b + .028*s, y, f"{b:.2f}", ha="left" if s > 0 else "right", va="center", color=INK, **bold(8))
    ax.text(-.03, y + .13, r["name"], ha="right", va="center", fontsize=8.5, color=INK, transform=T)
    ax.text(-.03, y - .25, r["n"], ha="right", va="center", fontsize=6.3, color=MUTE, transform=T)
    lo, hi = r["ci"]; clear = lo > 0 or hi < 0
    ax.text(1.10, y, f"{b-a:+.2f}".replace("-", "−"), ha="left", va="center", color=INK, transform=T, **(bold(8.5) if clear else dict(fontsize=8.5)))
    ax.text(1.235, y, f"{lo:+.2f} 至 {hi:+.2f}".replace("-", "−").replace("+0.00", "0.00"), ha="left", va="center", fontsize=7.5, color=INK if clear else MUTE, transform=T)
top = n - .42
ax.text(1.10, top, "差值", fontsize=7.5, color=MUTE, transform=T, va="bottom")
ax.text(1.235, top, "95% 区间", fontsize=7.5, color=MUTE, transform=T, va="bottom")
for x, c, t in ((.02, OLD, "旧版"), (.17, NEW, "新版")):
    ax.scatter([x], [top + .16], s=40, color=c, clip_on=False); ax.text(x + .025, top, t, fontsize=7.5, color=INK, va="bottom")
ax.set_xlim(0, 1.04); ax.set_ylim(-.55, n - .45)
ax.set_xticks([0, .25, .5, .75, 1]); ax.set_xticklabels(["0", "0.25", "0.5", "0.75", "1"], fontsize=7, color=MUTE)
ax.set_yticks([]); ax.grid(axis="x", color=GRID, lw=.6); ax.set_axisbelow(True); ax.tick_params(length=0)
for sp in ax.spines.values(): sp.set_visible(False)
fig.savefig(sys.argv[2], facecolor="white")
