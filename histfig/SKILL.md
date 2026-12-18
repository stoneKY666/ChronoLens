---
name: histfig
description: "为任意历史人物生成史镜 ChronoLens 同款单文件交互课件（3D 沙盘、时间轴、人物关系网、讲稿、问答）。当用户要求给某位历史人物做可视化/交互课件时使用。"
---

# 可视化历史人物（histfig）

用户要给某位历史人物做可视化课件时，直接运行下面的脚本，不要在对话里手写课程 JSON、不要自己改模板。

```sh
python <本技能目录>/scripts/histfig.py "人物姓名" --out <新的输出目录>
```

例如：

```sh
python /Users/stone/project/可视化/G09/histfig/scripts/histfig.py "王安石" --out outputs/wanganshi
```

脚本内部自动完成：CBDB 查证（本机有库时）、DeepSeek 写大纲和分幕旁白、校验修复、10 分钟课程数据、Kokoro 配音（有模型时，否则浏览器语音降级）、打包单文件 HTML。成功时标准输出是 JSON，其中 `html` 字段就是成品路径。

- 只需把 JSON 里的 `html` 路径交给用户；不要在回复里粘贴讲稿或 JSON。
- 脚本报错时，先运行 `python <本技能目录>/scripts/histfig.py check` 并把输出转告用户。
- 重名人物可加 `--person-id N`；不查 CBDB 加 `--no-cbdb`；其他参数见 `references/usage.md`。
