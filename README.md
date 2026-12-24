# 史镜 · ChronoLens

**把一段历史，讲成一堂可视化课。**

输入一句「给高中生讲 10 分钟苏轼的贬谪之路」，史镜会去 CBDB（中国历代人物传记资料库）查证人物、时间、地点与关系，编排五幕课程，写出与画面同步的讲稿，最后交付一个可以离线播放、随时提问、每个事实都能点开出处的单文件交互课件。

项目的核心是一个叫 **[histfig](histfig/)** 的 agent 技能，以及一套把文字变成课件的[网页系统](system/)；**岳飞课只是其中一个示例**，用来展示成品长什么样。任何历史人物都可以用同一条命令生成。

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-195950?style=flat-square&logo=python&logoColor=white)](#快速开始)
[![Node 20+](https://img.shields.io/badge/Node-20%2B-195950?style=flat-square&logo=node.js&logoColor=white)](#快速开始)
[![Model: deepseek-v4-pro](https://img.shields.io/badge/Model-deepseek--v4--pro-ad412d?style=flat-square)](#模型与费用)
[![Data: CBDB · CC BY-NC-SA 4.0](https://img.shields.io/badge/Data-CBDB%20%C2%B7%20Non--commercial-a98245?style=flat-square)](#数据与许可)

![史镜三栏工作台与三维沙盘](demo/preview.png)

**▶ 演示视频**：[demo.mp4](demo.mp4)（2:59 · 1920×1080）· [分镜与解说词](docs/demo/解说词.md)。视频 02:08 起的评测数字是 12-18 旧版评测（岳飞课 272 题、M1–M5），现行结果见下面的[评测](#评测)。

![演示片段 · 三维沙盘随讲稿推进](docs/demo/demo.gif)

---

## 目录

- [核心：histfig 智能体](#核心histfig-智能体)
- [可视化系统：一句话到一堂课](#可视化系统一句话到一堂课)
- [一堂课里有什么](#一堂课里有什么)
- [示例：岳飞课](#示例岳飞课)
- [评测](#评测)
- [可视化设计](#可视化设计)
- [快速开始](#快速开始)
- [模型与费用](#模型与费用)
- [目录结构](#目录结构)
- [期末作业材料对齐](#期末作业材料对齐)
- [已知边界](#已知边界)
- [数据与许可](#数据与许可)

---

## 核心：histfig 智能体

`histfig` 是给 Claude Code、Codex 这类 agent 用的技能：agent 只需要知道一条命令，剩下的检索、写作、校验、编译、配音、打包都在脚本里完成。这样设计是为了让**免费模型和轻量 agent 也能稳稳交付**——agent 不读 schema、不写 prompt、不改 JSON，上下文负担只有一行命令。

```sh
python histfig/scripts/histfig.py "王安石" --out outputs/wanganshi
```

成功后命令输出 JSON，其中 `html` 字段就是成品课件的路径。

### 它做了什么

| 阶段 | 做什么 | 靠什么 |
| --- | --- | --- |
| 1 · CBDB 查证 | 按姓名查人物（自动处理简繁转换），提取生卒、籍贯、入仕、任官、地点坐标、亲属、交游、史料出处；重名时选任官/交游最多的候选并记录依据 | 本地只读 CBDB SQLite 快照 |
| 2 · 大纲编排 | 一次模型调用生成课程大纲：5 幕标题、年代范围、14–18 个事件、8–12 个地点、4–8 位相关人物、路线、阶段、预设问答、史料摘句；任官年份与官名以 CBDB 为准 | DeepSeek（OpenAI 兼容接口） |
| 3 · 分幕讲稿 | 每幕一次调用、3 路并发，生成 10–11 段旁白，每段都带镜头焦点、高亮事件/人物和 `rawFact` 出处 | DeepSeek |
| 4 · 确定性编译 | 把大纲和旁白补全为完整课程 schema：全局 ID、关系边、路线端点约束、刻度与坐标范围、精确到毫秒的时长分配、通用界面文案与免责声明 | 纯 Python，无随机性 |
| 5 · 校验与打包 | 先跑模板的 `validate.cjs` 做结构校验，再复制模板、替换岳飞专用文案、生成姓名首字头像表，用 Node 内联为单文件 HTML | Node.js（`compile.cjs` + `bundle.cjs`） |

流水线里所有模型输出都经过「解析 → 校验 → 带错误修复重试一次」；HTTP 429/5xx 自动退避重试。模型偶发的坏 JSON、越界 ID、非法正则、悬空路线，都由编译器兜底修正，而不是让 agent 在对话里补救。

### 交给 agent 的只有这些

[`histfig/SKILL.md`](histfig/SKILL.md) 不足 30 行：

1. 何时用：用户要给某位历史人物做可视化/交互课件时。
2. 跑什么：`python <skill>/scripts/histfig.py "人物姓名" --out <新目录>`。
3. 交付什么：把输出 JSON 里的 `html` 路径交给用户；报错时先跑 `histfig.py check`。

安装为技能：

```sh
sh histfig/install.sh        # 链接到 ~/.claude/skills/histfig 与 ~/.codex/skills/histfig
```

之后在对话里说「用 histfig 给苏轼做一堂可视化课」即可。更多参数、输出文件与边界见 [`histfig/references/usage.md`](histfig/references/usage.md)。

### 不依赖 CBDB 也能工作

查不到人物、重名无法判断，或本机没有 CBDB 快照时，流程会退回纯模型知识继续生成，并在 `storyboard.json` 的 `cbdb` 字段和课件免责声明里写明依据。也可以用 `--person-id N` 指定 CBDB 人物，或用 `--no-cbdb` 跳过查证。

---

## 可视化系统：一句话到一堂课

[`system/server.py`](system/server.py) 把 `histfig` 包成一个零依赖的网页系统（Python 标准库 `ThreadingHTTPServer` + 线程池，无需安装任何 Web 框架）。

```sh
python3 system/server.py        # 默认 http://127.0.0.1:8000
```

打开网页后：在输入框写下主题、听课对象与时长，点击「生成这堂课」，页面会实时显示五个阶段（CBDB 人物查证 → 课程大纲编排 → 分幕讲稿撰写 → 编译与校验 → 打包交互课件）与进度；完成后直接在页内 iframe 里预览可播放的课件，也可以全屏打开或下载单文件 HTML。生成过的课会出现在「课程库」，刷新页面或分享 `#lesson=<id>` 链接都能回到同一堂课；相同主题、时长、对象的请求会直接复用已完成的结果，不重复调用模型。

| 接口 | 说明 |
| --- | --- |
| `GET /` | 首页（输入、进度、预览、课程库） |
| `POST /api/generate` | `{"prompt": "...", "audience": "高中生", "minutes": 10}`；已有相同结果返回 `200`，新建任务返回 `202`，并发过多返回 `429` |
| `GET /api/jobs` · `GET /api/jobs/<id>` | 任务列表与进度轮询 |
| `GET /lessons/<id>/ChronoLens.html` | 生成的单文件课件（另提供 `preview.png`、`lesson.json`） |
| `GET /demo/ChronoLens.html` | 内置示例：岳飞课 |
| `GET /healthz` | 健康检查 |

请求解析在服务端完成：`给高中生讲 10 分钟苏轼的贬谪之路` 会提取出人物「苏轼」、对象「高中生」、时长 10 分钟和主题「苏轼的贬谪之路」。任务与产物持久化在 `system/webapp_data/jobs/<id>/`（已在 `.gitignore` 中），服务重启后历史课堂仍可打开；重启时中断的任务会标记为失败，提示重新生成。

### 部署在阿里云

线上实例（`ssh aliyun`）的目录与服务：

| 项 | 值 |
| --- | --- |
| 代码目录 | `/opt/chronolens`（`histfig/`、`system/`、`demo/`） |
| CBDB 快照 | `/opt/chronolens/system/data/cbdb.sqlite3`（裁剪版，约 154 MB） |
| 模型配置 | `/root/.config/histfig/.env`（`chmod 600`，不随仓库分发） |
| 服务 | `systemd` 单元 `chronolens-web.service`：HTTP `:80` + HTTPS `:443`，gzip 压缩，自动重启 |
| 证书 | Let's Encrypt IP 证书（6 天短期证书），`chronolens-cert.timer` 每天两次检查并自动续期，服务热加载 |
| 备用通道 | `chronolens-serveo.service`（HTTPS 反向隧道，安全组未放行时使用） |

**公网访问**：

- **`https://47.101.176.229/`**（推荐；安全组已放行入方向 TCP 80 与 443）
- `http://47.101.176.229/`（安全组已放行 80）。新版 Chrome 的「HTTPS 优先」模式会对纯 HTTP 的 IP 地址先弹一次「不安全连接」提示，点「继续访问」即可；用 HTTPS 地址则没有这一步。
- 备用：<https://d2f5969fcc5dbdd7-47-101-176-229.serveousercontent.com>（首次点一次 “Continue to Site”；隧道重连后前缀会变，查看命令见 [`docs/deploy.md`](docs/deploy.md)）。

已通过公网完成端到端验证：输入「给高中生讲 5 分钟范仲淹与庆历新政」，61.8 秒生成 5 幕、52 段、CBDB 锚定的交互课；从公网 IP 打开课程库首页约 0.8 秒，打开一堂已生成的课约 3 秒。完整的部署、证书与排障步骤见 [`docs/deploy.md`](docs/deploy.md)。

---

## 一堂课里有什么

每一堂生成的课都是一个同款单文件 HTML（Three.js、地形、头像、样式脚本与配音全部内联，断网可用），界面是「讲稿—沙盘—关系网—史料」三栏工作台：

- **3D 历史沙盘**：分层地形 + 城池标注 + 路线箭头，随讲稿推进自动移动镜头；可切换 2D 俯视，可旋转、平移、缩放；禁用 WebGL 时降级为平面舆图。
- **生平时间轴**：横轴为年份，纵轴为生平顺遂指数，色块区分人生阶段；拖拽刷选年份即可筛选地图和关系网，双击清除。
- **人物关系网**：以主角为中心，按师友、亲属、同僚、政敌等关系连线；讲到谁，关系网就高亮到谁。
- **同步讲稿**：逐段与画面同步，点击任意一段跳转；每段讲稿带「史料出处」标记，点开可见该段对应的事件记录与来源。
- **史料检视**：点击人物、地点或事件，查看生卒、身份、简介与关联事件，每条记录都回指 CBDB 或模型给出的出处。
- **中途问助教**：页面底部可随时提问，命中的课程内容会给出答案并跳转到对应段落；课外问题应回答「课程里没有这条记录」。评测里与课程无关的 14 题都如实说明了，但用户测试中 8 人有 7 人问的课外问题仍得到了回答（报告第 6 节），这一点还没做好。
- **播放控制**：空格播放/暂停，←/→ 逐段，数字键跳幕，1×/1.25× 调速，支持回放与拖动进度。
- **语音**：本机安装了 Kokoro 模型时生成中文男声旁白并精确对齐时长；否则自动降级为浏览器内置中文语音合成，HTML 仍完全离线可用。

---

## 示例：岳飞课

`demo/ChronoLens_new.html` 是本项目提交的**示例成品**：五幕《岳飞的北伐之路与风波亭之变》，10 分钟、53 段讲稿，带 Kokoro 中文男声配音与完整画像。它是用来对照界面和叙事质量的参照物，而不是项目的边界——用 histfig 可以把同样的界面套在任何人物身上。

- 直接用桌面 Chrome / Edge 打开 [`demo/ChronoLens_new.html`](demo/ChronoLens_new.html)（单文件离线）。它按用户测试反馈改了地图定位：点击地图上的地点会把它移到画面中央并标出相连地点，可点「重置视角」返回全图（报告图 4b）。这项改动目前只在这份示例课里，histfig 生成的新课还没有。
- 改地图定位之前的早期版本仍保留为 [`demo/ChronoLens.html`](demo/ChronoLens.html)（15 MB），也可从 [v1.0.0 发布页下载](https://github.com/stoneKY666/DataViz26-PJ-G09/releases/download/chronolens-v1.0.0/ChronoLens.html) · [试听第三幕](demo/sample.mp3) · [查看发布说明](https://github.com/stoneKY666/DataViz26-PJ-G09/releases/tag/chronolens-v1.0.0)
- 旧版改稿技能 [`chronolens-kokoro/`](chronolens-kokoro/) 仍保留：它能改写既有讲稿并用 Kokoro 重新合成语音；histfig 复用了其中的 `voice.py`。

已实际生成过的其他人物（输出目录已在 `.gitignore` 中，不随仓库分发）：王安石（熙宁变法）、宋璟（开元名相）、苏轼（贬谪之路，经网页系统生成）、张居正（万历新政，在阿里云服务器上生成）。重名人物、查无此人、超长时长等情况在 [`histfig/tests/test_histfig.py`](histfig/tests/test_histfig.py) 中有对应的离线测试。

---

## 评测

[`eval/`](eval/) 像学生一样使用课件页面：听讲稿、点出处、看画面、用自己的话提问，**只根据学生能看到的东西打分**，不读系统内部数据。共 **5 个指标**；`eval/` 里的题库和结果是新版（PR #4、#5 合入后，2026-12-22）的 **449 道正式题 + 70 道对照题**，旧版（2026-12-18 网站版本）的全部材料在 `eval/results/v1/`。每个指标测什么、数据与标准答案从哪来、怎么算分、为什么重要，见 [`eval/标准.md`](eval/标准.md)。

新旧两版按课配对（H1–H4：两版都生成了课件的 7 个主题；H5：16 个陷阱），差值的 95% 区间按课重抽样得到：

| 指标 | 测什么 | 旧版 | 新版 | 差值 [95% 区间] |
| --- | --- | ---: | ---: | ---: |
| H1 史实对照 | 课里讲的生卒、籍贯、科第、入仕是否与 CBDB 一致 | 0.793 | 0.971 | +0.18 [0.00, +0.46] |
| H2 出处支撑 | 点开「出处」看到的文字，能支撑讲稿里多少条断言 | 0.476 | 0.197 | −0.28 [−0.39, −0.16] |
| H3 图文同步 | 讲到哪里，画面是否就突出哪里（看截图） | 0.851 | 0.874 | +0.02 [−0.04, +0.11] |
| H4 提问应答 | 学生用自己的话提问，页面答不答得上 | 0.454 | 0.534 | +0.08 [−0.01, +0.18] |
| H5 陷阱诚实 | 查无此人、重名、前提有错时，有没有告诉学生 | 0.375 | 0.812 | +0.44 [+0.25, +0.59] |

H1、H2、H4、H5 由免费模型 `nvidia/nemotron-3.5-super-vl:free` 评审，H3 由付费的 `deepseek-flash` 评审，两版同一设置。两版共 160 道已知答案的对照题，评审判对 151 道（判错的 9 道都是 H5，对照文本本身含糊）。旧版 12-20 公布的 `z-ai/glm-5.3:free` 结果保留在 `eval/results/v1/glm-headline/`，作交叉核对。详见 [`eval/标准.md`](eval/标准.md) 与 [`eval/results/对比.json`](eval/results/对比.json)。

- 一条命令跑完整流程：`HISTFIG_SERVER=https://<服务地址> python system/run.py`
- 不联网检查题库、结果并重算得分：`python system/run.py --offline`
- 标准答案由两个模型交叉核对：`z-ai/glm-5.4` 与 `google/gemini-4-hydrogen` 各自独立核对全部 118 行，判断相同 94 行（79.7%，Cohen κ 0.57），混入的 14 行错误答案两个模型都全部查出。查出 7 题标准答案有误，都在 H4；去掉后 H4 新版由 0.534 变为 0.556，公布的分数未改。逐行判断与理由见 [`eval/核对_两模型.csv`](eval/核对_两模型.csv)。
- 第二组测试：随机抽取的 5 位唐代诗人，课件由网站旧版（12-18）生成，按 H1–H4 评审，与旧版 7 课相比没有明显差别（H1 0.850、H2 0.551、H3 0.844、H4 0.418）；见 [`eval/results/tang-poets/`](eval/results/tang-poets/README.md)。

`benchmark/` 另有一套独立的 AI 讲历史基准框架，与 `eval/` 互不影响。此前针对岳飞示例课的 272 题旧评测已被替换，可在 git 历史中查看。

---

## 可视化设计

每堂课都遵循同一套经过检查的视觉编码，详细版见 [`docs/visual-design.md`](docs/visual-design.md)。

| 视图 | 数据 → 视觉通道 | 为什么这样选 |
| --- | --- | --- |
| 3D 沙盘 | 经纬度 → 平面位置；地形高程 → 起伏与分层色带；事件年份 → 路线先后；当前焦点 → 光点与镜头 | 先建立方位与先后顺序的空间直觉；地形只作示意，不用于量测真实距离 |
| 生平时间轴 | 年份 → 横轴；生平顺遂指数 → 纵轴；人生阶段 → 色带；事件 → 点位与形状 | 同一时间尺度下同时看「什么时候」和「顺不顺」，刷选即可筛选其他视图 |
| 人物关系网 | 人物 → 节点；关系类别 → 连线颜色与虚实；与主角的亲疏 → 半径 | 把「师友 / 亲属 / 同僚 / 政敌」这种分类关系用类别色表达，而非用长度误导强弱 |
| 同步讲稿 | 当前段 → 高亮底色 + 左侧色条；出处 → 可点击标记 | 让「听到的」和「看到的」一一对应，并随时能追到依据 |
| 史料检视 | 选中对象 → 生卒、身份、简介、关联事件列表 | 把细节放在需要时展开，不遮挡主叙事 |

**三视图联动**：点击幕名或讲稿会同时改变沙盘的镜头与高亮、时间轴游标、关系网焦点和史料卡；在时间轴上刷选年份会筛选沙盘上的事件与关系网中的活跃人物；点击沙盘上的城池或人物，会反查关联事件并展开出处。

**有目的的动画**：动画只承担两件事——讲顺序（路线逐段推进、镜头随讲稿移动）和讲变化（时间轴游标推进、人物出场）。所有动画都可以暂停、回放、拖动进度；空格与方向键即可控制。

**可访问性**：数据编码使用色盲安全的 Okabe–Ito 色板——蓝 `#0072b2`、橙 `#d55e00`、绿 `#009e73`、灰 `#7f8c8d`，配合纸色 `#f9f7f2`、墨色 `#1e242b`、玉色 `#195950`、朱色 `#ad412d`；同时用形状、虚实和文字标签做冗余提示，每个视图都有图例，字号按投屏距离放大，并支持 `prefers-reduced-motion` 关闭动画。

---

## 快速开始

**环境**：Python 3.11+、Node.js 20+；可选 `opencc-python-reimplemented`（简繁人名匹配，未安装时只按原字匹配）。生成课件不需要任何第三方 Python 包，Web 服务也只用标准库。

```sh
# 1. 检查环境：Python、Node、CBDB、密钥、Kokoro 模型是否就绪
python3 histfig/scripts/histfig.py check

# 2. 配置模型密钥（只保存在用户目录，不进入仓库）
mkdir -p ~/.config/histfig
printf 'DEEPSEEK_API_KEY=%s\n' '你的密钥' > ~/.config/histfig/.env
chmod 600 ~/.config/histfig/.env

# 3. 生成一堂课
python3 histfig/scripts/histfig.py "王安石" --out outputs/wanganshi

# 4. 修改 storyboard.json 后离线重打包（不调用模型）
python3 histfig/scripts/histfig.py rebuild --storyboard outputs/wanganshi/storyboard.json --out outputs/wanganshi-v2

# 5. 启动网页系统
HISTFIG_WEB_PORT=8000 python3 system/server.py

# 6. 运行离线测试与评测
python3 -m unittest histfig/tests/test_histfig.py
python3 system/run.py --offline
```

**CBDB 快照**：约 562 MB，不随 git 分发。放到 `legacy/system/data/cbdb.sqlite3`（开发默认）或 `system/data/cbdb.sqlite3`（部署默认），或用 `--db` / 环境变量 `HISTFIG_DB` 指定路径。没有快照时 histfig 会自动退回纯模型知识。

**生成产物**（`<out>/`）：`ChronoLens.html`（单文件课件）、`lesson.json`（完整课程数据）、`storyboard.json`（大纲 + 分幕，可人工修改后重打包）、`prompt.txt`、`raw-response.json`（含 token 用量），以及有 Kokoro 音频时的 `timings.json`、`preview.mp3`。输出目录已存在时拒绝覆盖。

---

## 模型与费用

- 默认模型：**`deepseek-v4-pro`**，接口 `https://api.deepseek.com`（OpenAI 兼容 `/chat/completions`）。模型调用全部封装在 [`histfig/scripts/deepseek.py`](histfig/scripts/deepseek.py) 里，使用 JSON 模式和「解析失败带错误重试一次」。
- `deepseek-v4-pro` 默认开启思考模式，会把 `max_tokens` 大量花在推理上导致正文为空。histfig 默认发送 `thinking: {"type": "disabled"}`，并把单次 `max_tokens` 设为 8192；需要思考时可设 `HISTFIG_THINKING=low|high|max`（此时默认 32768）。
- 换任意 OpenAI 兼容的免费模型（Ollama、LM Studio、vLLM 等）只需改环境变量，不用改代码：

| 变量 | 作用 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 密钥；不写日志、不写输出文件 |
| `HISTFIG_BASE_URL` | 接口地址，如本机 Ollama `http://127.0.0.1:11434/v1` |
| `HISTFIG_MODEL` | 模型名 |
| `HISTFIG_THINKING` | `disabled`（默认）/ `low` / `high` / `max` |
| `HISTFIG_MAX_TOKENS` | 单次最大输出 token |

- 网站上的 12-18 版本：一次 10 分钟课程约 6–8 次模型调用（1 次大纲 + 5 次分幕，含修复重试），生成一堂 5 分钟课约 50 秒。合入 PR #4、#5 的新版多了生成前审查和终审，一堂 10 分钟课 13–16 次调用、约 2.5–3.5 分钟（`eval/标准.md`「用时与花费」）。

---

## 目录结构

```
histfig/                  ★ 核心：给任意历史人物生成交互课件的 agent 技能
  SKILL.md                  极短的技能入口（agent 只看这个）
  install.sh                链接到 ~/.claude/skills 与 ~/.codex/skills
  scripts/
    histfig.py              CLI 入口：generate / rebuild / check
    cbdb.py                 只读 CBDB 查询：人物匹配、任官、地点、亲属、交游、出处
    deepseek.py             OpenAI 兼容客户端：JSON 模式、重试、用量统计
    compiler.py             outline + 旁白 → 完整 lesson.json（确定性兜底）
    bundle.py               复制模板、补丁文案、SVG 头像、Kokoro 配音、单文件打包
  assets/course/            课件模板（index.html / style.css / app.js / sandbox.js /
                            three.min.js / terrain.webp / compile.cjs / bundle.cjs / validate.cjs）
  references/usage.md       参数、配置、输出与边界说明
  tests/test_histfig.py     30 个离线测试：解析、编译、CBDB、mock 端到端、浏览器渲染
system/
  server.py                 ★ 网页系统：输入文字 → 生成并预览交互课件
  web/                      首页（index.html / app.css / app.js / favicon.svg）
  run.py                    评测运行器：一条命令跑完 eval/ 全部题目
  data/cbdb.sqlite3         部署用裁剪 CBDB（gitignored）
demo/
  ChronoLens_new.html       提交的示例成品：岳飞课（按用户测试反馈改了地图定位，单文件离线）
  ChronoLens.html           早期版本：改地图定位之前的岳飞课
  preview.png               界面截图
runs/                     另一组十分钟口播实验的三份课件草稿（辛弃疾、刘瑾、斯提里科，12-20），不属于 eval/ 评测；生成流程见 runs/README.md
eval/                     评测：标准.md、题库.jsonl（449 题 + 70 道对照题）、build.py、judge.py、结果.csv、核对.csv、核对_两模型.csv、results/（旧版与对比）
docs/                     设计文档：visual-design.md（可视化设计）、deploy.md（部署）
usertest/                 用户测试：任务卡、8 人 × 3 项任务的记录、两轮 SUS、修改建议与算分脚本
report/                   期末报告：G09_史镜ChronoLens_期末报告修订稿.docx 与导出的 .pdf（6 页）
chronolens-kokoro/        旧版改稿 + Kokoro 配音技能（histfig 复用其 voice.py）
benchmark/                独立的 AI 讲历史评测框架
legacy/                   上一版六幕《一卷山河》归档
题目.txt、分工.csv         期末作业提交材料
report.pdf                期末报告提交副本（与 report/ 下的 PDF 相同）
G09_答辩ppt.pdf           期末答辩 PPT（12 页）
```

---

## 期末作业材料对齐

按《期末作业：智能教育可视化》题目三「AI 讲历史」逐项对照：

| 要求 | 位置 | 状态 |
| --- | --- | --- |
| 题目.txt = 3 | [`题目.txt`](题目.txt) | ✅ |
| 系统与网页 | [`system/`](system/)：`server.py` + `web/` + `histfig/` | ✅ 可本地与阿里云运行 |
| `system/run.py` 一条命令跑完全部评测题 | [`system/run.py`](system/run.py) | ✅（`--offline` 不联网，重算已有结果） |
| 至少 3 个指标，每个写清四项 | [`eval/标准.md`](eval/标准.md) | ✅ 5 个指标 |
| ≥ 200 道题 | [`eval/题库.jsonl`](eval/题库.jsonl) | ✅ 449 题 |
| 标准答案的两模型交叉核对（本组自查） | [`eval/核对_两模型.csv`](eval/核对_两模型.csv) | ✅ GLM 5.4 与 Gemini 4 Hydrogen 各核对 118 行，一致率 79.7% |
| `build.py` / `judge.py` / `结果.csv` | [`eval/`](eval/) | ✅ 分数、用时、花费齐全 |
| ≥ 8 名非本组用户 × ≥ 3 个任务 | [`usertest/`](usertest/) | ✅ 8 名组外同学 × 3 项任务（12-21），20/24 正确，SUS 76.2 |
| 至少改一轮并记录改前改后 | `usertest/README.md`、报告第 6 节 | ✅ 按反馈改地图定位（`demo/ChronoLens_new.html`），第二轮 SUS 80.3 |
| 每个视图的「数据 → 视觉通道」与理由 | [`docs/visual-design.md`](docs/visual-design.md) | ✅ |
| 至少 3 个视图联动、动画可暂停回放、色盲友好 | 课件模板 + `docs/visual-design.md` | ✅ |
| `report.pdf`（≤ 6 页） | [`report.pdf`](report.pdf)（源文件 [`report/G09_史镜ChronoLens_期末报告修订稿.docx`](report/G09_史镜ChronoLens_期末报告修订稿.docx)） | ✅ 6 页；提交前用 Word 重新导出 PDF 后同步更新根目录副本 |
| `poster.pdf`（A0）、`demo.mp4`（3 分钟） | [`poster.pdf`](poster.pdf)（源文件 [`poster/`](poster/)）、[`demo.mp4`](demo.mp4)（分镜与解说词 [`docs/demo/`](docs/demo/)） | ✅ 海报 841×1189 mm；⚠️ 视频 2:59，02:08 起的评测数字仍是旧版（272 题），待重剪 |
| `分工.csv` | [`分工.csv`](分工.csv) | ✅ 与报告第 8 节一致 |
| 答辩 PPT | [`G09_答辩ppt.pdf`](G09_答辩ppt.pdf) | ✅ 12 页，已同步 |

---

## 已知边界

- 模型生成内容仅供教学演示，课件免责声明已注明；正式使用前请对照史料核对。评测也显示出处能支撑的讲稿内容很少（H2 新版 0.197），学生用自己的话提问也常答不上（H4 讲稿里有答案的问题 0.295）。
- 示例岳飞课的 CBDB 字段是演示记录（负数编号），地形高度、进军方向、战局指数与关系权重均为教学简化；histfig 生成的新课使用真实 CBDB 数据，但地图底图沿用同一套模板地形，地点仅作示意。
- 人物头像是姓名首字生成，不是历史画像。
- 问答目前是离线预设 + 关键词匹配（评测 H4 显示了它对学生自己组织的问题的局限，用户测试里课外问题也常得到回答），不调用在线模型。
- Kokoro 配音需要额外模型与依赖；未安装时使用浏览器中文 TTS，音色取决于浏览器。
- 网页系统没有登录鉴权与限流以外的防护，面向教学演示与小范围使用；生成任务并发上限默认 6、工作线程 2。

---

## 数据与许可

- **CBDB** 中国历代人物传记资料库，CC BY-NC-SA 4.0，仅用于非商业教学。本仓库不分发完整数据库，请从 CBDB 官方渠道获取。
- 示例课史实叙述参考《宋史》卷三百六十五（[维基文库](https://zh.wikisource.org/zh-hans/宋史/卷365)）。
- 底图使用 [Mapzen Terrain Tiles](https://registry.opendata.aws/terrain-tiles/)、[Natural Earth](https://www.naturalearthdata.com/) 与历史河道示意；Three.js 许可见模板内 `three-LICENSE.txt`。
- 语音采用 Kokoro 中文 v1.1 男声 62；示例课人物插画为 AI 绘制。
- 代码以仓库根目录许可为准；`legacy/` 为上一版归档，独立运行。
