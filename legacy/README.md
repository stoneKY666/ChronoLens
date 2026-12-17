# 一卷山河 · Shanhe Scroll

> 本目录是旧版六幕《一卷山河》的归档。最新版是仓库根目录的「史镜 · ChronoLens AI」。以下命令与路径均以仓库根目录为当前目录。

一堂面向高中生的岳飞交互课。六幕讲堂、三篇诗词、30 条任官记录，配有可离线播放的普通话合成旁白。

![鄂州江楼](report/assets/tower.png)

[三分钟样片](demo.mp4) · [解说词](docs/三分钟解说词.md) · [六页报告](report/report.pdf) · [A0 海报](poster/poster.pdf) · [设计复核](docs/visual-encoding.md)

## 本地运行

使用 Node.js 22.12 以上版本和 Python 3.10 以上版本。从仓库根目录运行：

```sh
npm --prefix legacy/system/web ci
npm --prefix legacy/system/web run build -- --base ./
python3 -m http.server 5188 --directory legacy/system/web/dist --bind 127.0.0.1
```

打开 [本地讲堂](http://127.0.0.1:5188/)。开发模式可运行 `npm --prefix legacy/system/web run dev`。音频和地形均已随仓库提供，运行课堂无需外部 API 或原始数据库。

## 一次课堂探索

1. 点起卷。A 暂停或继续，空格逐句推进，左箭头回退，1 至 6 跳幕。顶栏可静音、重听本句、切换写意场景与地图。
2. 在鄂州打开诗词，选《小重山》的声响单元格，对照 3/8 的命中行与原文，播放全文。词表与作品分行见 `legacy/system/web/src/verse.json`。
3. 问史官“朱仙镇离汴京多远？”，点“带我去看”，核对《宋史》卷 365。地图线条只示意方向。
4. 打开任官图谱，选第三幕与鄂州。核对 1135 年的制置使记录 392367。第四幕起任数为零，不能据此断言当年没有历史事件。
5. 在临安切换朝廷和军中，比较出场人物。顶栏评测展示离线脚本分数。

## 复现与边界

- `python3 legacy/system/run.py` 执行 240 题，更新评测结果及网页源数据。重新构建后静态包才反映最新得分。预测文件和汇总可本地再生成。
- 网页配音使用云希（29 段讲稿）与晓晓（3 篇诗词）。本地播放无需语音服务。重新生成时需安装 `edge-tts==7.4.2`、FFmpeg、ffprobe，再运行 `python3 legacy/system/tools/narrate.py`。此操作会把已公开的讲稿和诗词发往微软语音服务。三分钟视频仍使用原版配音。
- 报告和海报是可编辑 HTML，打印时启用背景图形和 CSS 页面尺寸。视频自带解说及中文字幕。
- 课程为固定剧本，问答为离线规则检索。网页与评测的检索实现不同。独立双人核验、真实用户测试、分工署名仍待完成。
- 数据来自 CBDB 人物 8175、维基文库《宋史》、Terrarium、Natural Earth。诗词按岳飞名下通行本选录，未做异文校勘。CBDB 衍生数据沿用 CC BY-NC-SA 4.0，用于非商业教学。原始数据库未上传。
