# histfig 使用与配置

`histfig` 把一条历史人物请求变成与 `demo/ChronoLens.html` 同款的单文件离线交互课件。所有模型调用、校验、打包都在脚本内完成，agent 只需要调用一条命令。

## 快速开始

```sh
# 1. 检查环境（Python、Node、CBDB、密钥、Kokoro 模型）
python histfig/scripts/histfig.py check

# 2. 生成课件
python histfig/scripts/histfig.py "王安石" --out outputs/wanganshi

# 3. 修改 storyboard.json 后离线重打包（不调用模型）
python histfig/scripts/histfig.py rebuild --storyboard outputs/wanganshi/storyboard.json --out outputs/wanganshi-v2
```

成功后输出 JSON，其中 `html` 是成品路径，`lesson`、`storyboard` 等文件同在该目录。

## 安装为 skill

```sh
sh histfig/install.sh        # 链接到 ~/.claude/skills/histfig（以及 ~/.codex/skills/histfig）
```

之后在 Claude Code / Codex 里直接说“用 histfig 给王安石做可视化课件”即可。

## 模型配置

默认调用 DeepSeek 的 OpenAI 兼容接口：

- 接口：`https://api.deepseek.com`（`/chat/completions`）
- 模型：`deepseek-v4-pro`
- 密钥：优先读环境变量 `DEEPSEEK_API_KEY`；没有则读 `~/.config/histfig/.env`（权限 600，不在仓库内）。

可覆盖的环境变量：

| 变量 | 作用 |
|---|---|
| `DEEPSEEK_API_KEY` | API 密钥（不写日志、不写输出文件） |
| `HISTFIG_BASE_URL` / `DEEPSEEK_BASE_URL` | 接口地址，例如本机 Ollama `http://127.0.0.1:11434/v1` |
| `HISTFIG_MODEL` / `DEEPSEEK_MODEL` | 模型名 |
| `HISTFIG_THINKING` | 思考模式：默认 `disabled`（`deepseek-v4-pro` 默认会先长篇思考，容易吃光输出预算）；可设 `low`/`high`/`max` |
| `HISTFIG_MAX_TOKENS` | 单次最大输出 token，默认 8192（关闭思考时）或 32768（开启思考时） |

也可以直接用命令行参数 `--model`、`--base-url`。换成任意 OpenAI 兼容的免费本地模型时不需要改代码。

## 命令行参数

```
python histfig.py "人物姓名" --out 新目录 [选项]
python histfig.py rebuild --storyboard storyboard.json --out 新目录 [--minutes 10] [--audio auto]
  --person-id N    指定 CBDB 人物编号（重名时）
  --db PATH        指定 CBDB 数据库路径（默认 legacy/system/data/cbdb.sqlite3）
  --no-cbdb        不查 CBDB，纯模型知识
  --minutes 10     课程总时长（分钟），默认 10
  --model NAME     覆盖模型
  --base-url URL   覆盖接口地址
  --audio auto     音频：auto（Kokoro 优先，浏览器 TTS 降级）/ tts / browser
  --speed 0.95     Kokoro 语速
  --cache DIR      Kokoro 语音缓存目录
```

## 流水线

1. **CBDB 锚定（可选）**：自动查找 `legacy/system/data/cbdb.sqlite3`，按姓名匹配人物，抽取生卒、籍贯、入仕、任官、地点坐标、亲属、交游、出处。重名时优先任官/交游最多的一位并记录候选；查不到或没有数据库时退回模型知识，并在课件免责声明中注明。
2. **两阶段写作（DeepSeek）**：阶段 A 生成课程大纲（5 幕、8–12 地点、14–18 事件、4–8 人物、8–12 路线、5–8 阶段、4 问答、2 摘句）；阶段 B 逐幕生成 10–11 段旁白（并发 3 路）。解析容忍代码围栏和 `<think>`；失败自动带错误修复一次；HTTP 429/5xx 退避重试。
3. **确定性编译**：把大纲 + 旁白补全为 `assets/course/lesson.json` 的完整 schema（ID、演示记录、关系边、路线约束、刻度、时长精确分配为 `minutes × 60000` 毫秒、通用界面文案与免责声明）。
4. **校验与打包**：调用模板的 `validate.cjs` 校验，再在临时目录复制模板、替换岳飞专用文案、生成 3×3 SVG 姓名头像、运行 `compile.cjs` 和 `bundle.cjs` 生成单文件 `ChronoLens.html`。仓库里的模板原文件不会被改动。

## 输出目录

```
<out>/
  ChronoLens.html      单文件离线课件（与 demo 同款界面）
  lesson.json          完整课程数据
  storyboard.json      大纲 + 分段旁白（可人工修改后重跑）
  prompt.txt           发给模型的提示
  raw-response.json    模型原始返回与 token 用量
  timings.json         有 Kokoro 音频时生成
  preview.mp3          有 Kokoro 音频时生成
```

## 音频

- 检测到 `chronolens-kokoro/assets/model/model.int8.onnx` 且 Python 依赖（`sherpa-onnx`、`numpy`、`scipy`、`lameenc`）可用时，调用现有 `chronolens-kokoro/scripts/voice.py` 合成 Kokoro v1.1 中文男声 62，输出 `narration.mp3`。
- 否则 `meta.audio` 置空，页面使用浏览器自带中文语音合成（`speechSynthesis`）逐段朗读，HTML 仍可离线打开。
- `--audio tts` 强制要求 Kokoro，缺模型或缺依赖时直接报错；`--audio browser` 强制浏览器 TTS。

## 已知边界

- 模型生成内容仅供教学演示，课件免责声明已注明，使用前请核对史料。
- 地图底图沿用史镜模板（中国东部地形），地点超出模板范围时自动扩展范围，仅作示意。
- 头像为姓名首字示意，不是历史画像。
- 人物查不到或重名时仍会尽力生成，并在 `storyboard.json` 的 `cbdb` 字段和课件免责声明中注明依据。
- 输出目录已存在时拒绝覆盖。
