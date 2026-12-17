# 本地运行和模型接入

## 在 Codex 中使用

可用以下请求测试。

- `$chronolens-kokoro 把我给的这段中文用史镜男声读出来，给我 MP3。`
- `$chronolens-kokoro 把岳飞第三幕开头改成老师提问，保留史实和十分钟总时长，打包成离线课件。`
- `$chronolens-kokoro 用我在 Ollama 里运行的模型改写第二幕，先检查模型列表，再校验和本地配音。`

## 准备环境

从 ZIP 安装时将整个 chronolens-kokoro 目录放到 Codex 技能目录。若希望只在独立命令行使用，将其解压到任意路径即可。下列 PowerShell 示例从工作项目运行。根据实际解压路径修改 $root。已配置好本机依赖时只需运行 check。

```powershell
$root = Join-Path $HOME '.codex/skills/chronolens-kokoro'
$cli = Join-Path $root 'scripts/chronolens.py'
python $cli check
```

移到新电脑时使用 Python 3.10 或更高版本及匹配的二进制依赖。测试环境为 Windows x64、Python 3.10、sherpa-onnx 2.0.4 和 Node.js 24。Python 环境缺少包时，在虚拟环境中运行以下命令。

```powershell
python -m pip install -r "$root/scripts/requirements.txt"
python $cli check
```

Kokoro 模型和男声参数随包附带，语音合成不依赖语言模型服务。打包工作台还需要 Node.js 18 或更高版本。安装了依赖即可离线配音。使用 ZIP 时无需复制本机专用的 .runtime 文件夹。

## 三种改稿方式

### 直接用当前对话模型

把每个需要修改的段落写成 JSON 数组中的一个对象，保持原编号。打开 assets/course/lesson.json 查看允许的编号与证据。只改一段时可参考下方内容。

```json
[{"id":"seg_3_1","text":"先看地图上的郾城。绍兴十年七月，岳飞在这里击退了金军。"}]
```

### 免费网页版模型

运行下方命令得到含任务、原文和证据的提示文件。将提示词交给选定模型，保存返回的 JSON 数组为 patch.json。脚本接受纯 JSON、带 JSON 代码围栏的数组或只含 segments 的对象。全文改写时按幕逐次处理。

```powershell
python $cli prompt --act 3 --goal "增强讲课的现场感，避免虚构对话" --out prompt.txt
```

### 本机模型或已授权的 API

接口需兼容 GET /v1/models 和 POST /v1/chat/completions。若已知模型名可跳过列表查询。下方以 [Ollama 的兼容接口](https://docs.ollama.com/api/openai-compatibility) 为例。将 $model 替换成服务返回的实际编号。使用 [LM Studio](https://lmstudio.ai/docs/developer/openai-compat) 时可将地址改为其本地服务器显示的 API 基址。

```powershell
$api = 'http://127.0.0.1:11434/v1'
python $cli models --base-url $api
$model = '替换为实际模型编号'
python $cli draft --base-url $api --model $model --segment seg_3_1 --goal "先向学生提问，再点出战场" --out patch.json
```

可用 `--act 3` 代替 `--segment seg_3_1`。draft 检查编号是否齐全、顺序是否一致。失败时按段缩小请求。脚本仅发送选定段落的原文、编号、相关证据和改稿目标。确认服务运行的是本地模型，部分本地代理也可能转发到云端。

非本机 API 必须显式给出受信任的 HTTPS 基址及 `--remote`，需要认证时另加 `--use-key`，从进程环境变量 CHRONOLENS_API_KEY 读取。不要把密钥写进命令、日志、讲稿或技能文件。是否免费取决于选定服务和账户额度。包内不附带通用语言模型、账号或密钥。

## 合成与打包

```powershell
python $cli validate patch.json
python $cli build --patch patch.json --cache work/voice-cache --out outputs/新课程
python $cli speak 讲稿.txt --out outputs/单独配音
```

- 验证结构不能证明历史事实正确。检查改稿是否仍受该段 citation 支持。
- 调整男声语速用 `--speed 0.95`。改变语速会重算音频。修改一个段落默认复用其余缓存。用 `--cache` 指定自己控制的本地目录可保留新片段，未指定时临时缓存随构建清理。
- build 支持多次传入 `--patch`，相同编号只能出现一次。生成 ChronoLens.html、narration.mp3、lesson.json、preview.mp3 与 timings.json。timings.json 各列依次是编号、起点毫秒、含停顿时长、纯语音时长。整课变动较大可加 `--natural` 自动确定总时长。
- speak 处理任意中文纯文本，保留分段时间到 segments.json。音频为 24 kHz 单声道 MP3。较长文本按句切分，英文与数字请先写成中文读音，三到四位的年份自动转换。

## 资源

模型取自 [sherpa-onnx Kokoro v1.1 中文版](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html)，保留原始量化模型、声线、词典、tokens 及 assets/model/LICENSE。运行时固定编号 62。文件校验清单见 checksums.json。

课件沿用史镜的岳飞教学演示数据，底图基于 Mapzen Terrain Tiles、Natural Earth 与历史河道示意。人物为 AI 示意图。史料主要参考《宋史》卷三百六十五。Three.js 与 OrbitControls 保留原许可。
