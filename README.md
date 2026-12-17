# 史镜 · ChronoLens AI

仓库结构：`demo/` 与 `chronolens-kokoro/` 为 ChronoLens 本体；`benchmark/` 为独立的 AI 讲历史评测框架；`legacy/` 归档上一版六幕《一卷山河》。

以岳飞北伐与风波亭之变为主题的五幕交互课。课长 10 分钟，含 53 段中文男声讲稿。与 `legacy/` 中的六幕版《一卷山河》独立运行。

[下载离线 Demo](https://github.com/stoneKY666/DataViz26-PJ-G09/releases/download/chronolens-v1.0.0/ChronoLens.html) · [下载完整 Skill](https://github.com/stoneKY666/DataViz26-PJ-G09/releases/download/chronolens-v1.0.0/chronolens-kokoro.zip) · [试听第三幕](demo/sample.mp3) · [查看发布说明](https://github.com/stoneKY666/DataViz26-PJ-G09/releases/tag/chronolens-v1.0.0)

![史镜三栏工作台与三维沙盘](demo/preview.png)

## 打开课件

下载 [demo/ChronoLens.html](demo/ChronoLens.html)，使用桌面 Chrome 或 Edge 打开。Three.js、OrbitControls、地形、画像和配音都在单文件内。默认停在第三幕，单击第一幕后按空格从头播放。

- 通过左键旋转、右键平移、滚轮缩放探索沙盘。切换到 2D 俯视可查看城池相对位置。禁用 WebGL 时使用平面舆图。
- 刷选 1134 至 1140 年，观察北伐路线和人物变化。单击城池或人物可查阅关联事件，双击时间轴清除筛选。
- 试问“为什么得胜后还要班师”。课堂问答使用离线预设与关键词匹配。

## 使用 Kokoro 男声 Skill

解压版本附件中的 `chronolens-kokoro.zip`，将整个 `chronolens-kokoro` 文件夹放入 Codex 的 skills 目录。完整附件包含中文模型和 53 段语音缓存。仓库中保留[技能脚本与模板](chronolens-kokoro/)，模型和缓存仅随发布附件提供。

- [安装与免费模型接入指南](chronolens-kokoro/references/usage.md)
- [示例改稿](chronolens-kokoro/assets/example.json) · [课程数据](chronolens-kokoro/assets/course/lesson.json) · [JSON Schema](chronolens-kokoro/assets/course/lesson.schema.json)

安装依赖后，可以在 Codex 中输入“$chronolens-kokoro 把岳飞第三幕第一段改成提问式开场，保留十分钟时长，生成离线 HTML”。也可以只用 Python 生成旁白，打包课件需要 Node.js。接入本地语言模型时需另行运行兼容服务。

## 资料说明

本课按 CBDB 字段组织教学示例，负数主键仅供演示。地形高度、进军方向、战局指数与关系权重均作教学简化。史实叙述参考[《宋史》卷三百六十五](https://zh.wikisource.org/zh-hans/宋史/卷365)。底图使用 [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)、[Natural Earth](https://www.naturalearthdata.com/) 与历史河道示意。人物为 AI 插画，音频采用 Kokoro 中文 v1.1 男声 62。依赖许可见模板和完整附件。
