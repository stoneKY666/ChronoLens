# 部署文档：本地与阿里云

网页系统 [`system/server.py`](../system/server.py) 只依赖 Python 3.11 标准库，外加 `histfig` 生成流程所需的 Node.js 20+ 与 CBDB 快照。下面给出本地运行与阿里云部署的完整步骤。

## 一、本地运行

```sh
# 1. 配置模型密钥（仅保存在用户目录，权限 600）
mkdir -p ~/.config/histfig
printf 'DEEPSEEK_API_KEY=%s\n' '你的密钥' > ~/.config/histfig/.env
chmod 600 ~/.config/histfig/.env

# 2. 检查环境
python3 histfig/scripts/histfig.py check

# 3. 启动网页系统（默认 127.0.0.1:8000）
python3 system/server.py
```

打开 <http://127.0.0.1:8000/>，输入「给高中生讲 10 分钟苏轼的贬谪之路」，约 1 分钟即可在页内看到生成好的课件。

可用环境变量：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `HISTFIG_WEB_HOST` | `0.0.0.0` | 监听地址 |
| `HISTFIG_WEB_PORT` | `8000` | 监听端口 |
| `HISTFIG_WEB_DATA` | `system/webapp_data` | 任务与产物持久化目录 |
| `HISTFIG_WEB_WORKERS` | `2` | 后台生成线程数 |
| `HISTFIG_WEB_MAX_ACTIVE` | `6` | 同时排队/运行的任务上限 |
| `HISTFIG_DB` | 自动查找 | CBDB 快照路径 |

## 二、阿里云部署（当前线上实例）

线上实例通过 `ssh aliyun` 访问（公网 IP `47.101.176.229`，Alibaba Cloud Linux 3，root 用户）。已完成的配置如下。

### 1. 程序目录

```
/opt/chronolens/
  histfig/                    技能与脚本、课件模板（含 assets/sources.json 检索资料，约 7 MB）
  system/server.py            网页系统
  system/web/                 首页静态资源
  system/data/cbdb.sqlite3    裁剪后的 CBDB 快照（约 154 MB，gitignored）
  demo/ChronoLens.html        示例课件
  chronolens-kokoro/          语音脚本；模型装在 assets/model（当前停用，见 §8）
/root/.config/histfig/.env    模型密钥（chmod 600）
```

依赖：Python 3.11（`python3.11`）、Node.js 20、`opencc-python-reimplemented`（简繁人名匹配）。系统里没有 Kokoro 模型时自动使用浏览器 TTS，无需额外安装。

### 2. 上传与更新

```sh
# 本地打包（排除输出、缓存；COPYFILE_DISABLE 避免产生 ._ 文件）
COPYFILE_DISABLE=1 tar czf /tmp/chronolens-deploy.tgz --exclude='__pycache__' --exclude='.DS_Store' --exclude='._*' \
  histfig/SKILL.md histfig/scripts histfig/assets histfig/references \
  system/server.py system/run.py system/web demo/ChronoLens.html demo/ChronoLens_new.html \
  chronolens-kokoro/scripts/voice.py chronolens-kokoro/scripts/requirements.txt \
  chronolens-kokoro/references/checksums.json

# 备份现有代码（不含 CBDB 与任务数据）
ssh aliyun 'tar czf /root/chronolens-code-backup-$(date +%F).tgz -C /opt/chronolens histfig system/server.py system/web demo'

scp /tmp/chronolens-deploy.tgz aliyun:/tmp/
ssh aliyun 'tar xzf /tmp/chronolens-deploy.tgz -C /opt/chronolens && rm /tmp/chronolens-deploy.tgz \
  && find /opt/chronolens -name "._*" -delete && chown -R root:root /opt/chronolens/histfig /opt/chronolens/system /opt/chronolens/demo /opt/chronolens/chronolens-kokoro \
  && systemctl restart chronolens-web'

# 首次部署还需要上传裁剪后的 CBDB 与密钥
scp system/data/cbdb.sqlite3 aliyun:/opt/chronolens/system/data/cbdb.sqlite3
scp ~/.config/histfig/.env aliyun:/root/.config/histfig/.env
ssh aliyun 'chmod 600 /root/.config/histfig/.env'
```

### 3. systemd 服务

`/etc/systemd/system/chronolens-web.service`：

```ini
[Unit]
Description=ChronoLens web system (histfig agent)
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/chronolens
Environment=HISTFIG_WEB_PORT=80
Environment=HISTFIG_WEB_HOST=0.0.0.0
Environment=HISTFIG_WEB_WORKERS=2
Environment=HISTFIG_WEB_MAX_ACTIVE=6
Environment=PYTHONUNBUFFERED=1
Environment=HISTFIG_WEB_TLS_CERT=/etc/chronolens/lego/certificates/47.101.176.229.crt
Environment=HISTFIG_WEB_TLS_KEY=/etc/chronolens/lego/certificates/47.101.176.229.key
Environment=HISTFIG_WEB_TLS_PORT=443
ExecStart=/usr/bin/python3.11 /opt/chronolens/system/server.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

```sh
systemctl daemon-reload
systemctl enable --now chronolens-web
systemctl status chronolens-web
curl -s http://127.0.0.1/healthz      # {"ok": true, ...}
```

任务产物保存在 `/opt/chronolens/system/webapp_data/jobs/<id>/`，重启服务后仍可访问已生成的课堂。服务对 HTML/CSS/JS/JSON 启用 gzip（示例课 15.4 MB → 9.1 MB，生成的课约压缩一半）。

### 4. 公网访问

安全组（`sg-uf69ob3jz05a13meqs94`）的**入方向**需要两条规则，授权对象 `0.0.0.0/0`（或答辩现场出口 IP）：

| 协议 | 端口 | 用途 | 状态 |
| --- | --- | --- | --- |
| 自定义 TCP | 80 | HTTP 访问 + Let's Encrypt 证书验证（HTTP-01） | 已放行 |
| 自定义 TCP | 443 | HTTPS 访问 | 已放行 |

注意规则要加在「入方向」，加在「出方向」不会生效。保存后几秒内生效，无需重启服务。

验证：

```sh
curl -s http://47.101.176.229/healthz
curl -s https://47.101.176.229/healthz
```

**为什么要 HTTPS**：新版 Chrome 默认开启「HTTPS 优先」，直接输入 `http://<IP>` 会先显示一次「不安全连接」提示（自动化测试中表现为 `ERR_BLOCKED_BY_CLIENT`），点「继续访问」后才能进入。走 HTTPS 就没有这一步。

### 5. IP 证书（Let's Encrypt）

服务器用 [lego](https://github.com/go-acme/lego)（`/usr/local/bin/lego`）为 IP `47.101.176.229` 申请 Let's Encrypt 的 `shortlived` 证书（有效期约 6 天，IP 证书只提供这一种）。验证方式为 HTTP-01：lego 把 token 写入 `/opt/chronolens/system/webapp_data/acme/.well-known/acme-challenge/`，由 `server.py` 在 80 端口提供，因此证书申请和续期都**不需要停服务**。

首次申请：

```sh
lego run --accept-tos --email "" --server letsencrypt --profile shortlived --key-type EC256 \
  --domains 47.101.176.229 --http --http.webroot /opt/chronolens/system/webapp_data/acme \
  --path /etc/chronolens/lego
```

证书与私钥在 `/etc/chronolens/lego/certificates/`（权限 600）。自动续期由 `chronolens-cert.timer` 每天 03:17、15:17 前后触发 `chronolens-cert.service`；lego 在剩余约一半有效期时才真正续期，其余时候跳过。`server.py` 每 10 分钟检查证书文件，有更新就热加载，无需重启。

```sh
systemctl list-timers chronolens-cert.timer
journalctl -u chronolens-cert -n 20 --no-pager
openssl x509 -in /etc/chronolens/lego/certificates/47.101.176.229.crt -noout -dates
```

### 6. 备用：HTTPS 反向隧道（无需安全组）

| systemd 单元 | 方式 | 说明 |
| --- | --- | --- |
| `chronolens-serveo.service`（启用） | `ssh -R 80:127.0.0.1:80 serveo.net` | 首次访问会有一次 “Serveo Browser Warning” 提示页，点 “Continue to Site” 后记住 cookie；地址形如 `https://<前缀>-47-101-176-229.serveousercontent.com`，重连后前缀变化 |
| `chronolens-tunnel.service`（已停用） | `cloudflared tunnel --url http://127.0.0.1:80` | 匿名快速隧道被 Cloudflare 返回 429 限流 |
| `chronolens-pinggy.service`（已停用） | `ssh -p 443 -R0:127.0.0.1:80 a.pinggy.io` | 免费版 60 分钟过期且大文件严重限速 |

查看当前 serveo 地址：

```sh
ssh aliyun 'grep -aoE "https://[a-z0-9-]+-47-101-176-229\.serveousercontent\.com" /var/log/chronolens-serveo.log | tail -1'
```

安全组放行 443 后，可以执行 `systemctl disable --now chronolens-serveo` 关闭隧道。

### 7. 常用排障

| 现象 | 检查 |
| --- | --- |
| `curl 127.0.0.1/healthz` 无响应 | `systemctl status chronolens-web`、`journalctl -u chronolens-web -n 50 --no-pager` |
| 页面能开但生成报错 | 在服务器上跑 `cd /opt/chronolens && python3.11 histfig/scripts/histfig.py check`；重点看 `cbdb_ok`、`api_key_configured`、`node` |
| 生成很慢或报空响应 | 确认 `HISTFIG_THINKING` 未被设为开启；默认 `disabled` 时 5 分钟课约 50 秒 |
| 外网超时 | 安全组**入方向**是否放行 80/443；`ss -ltnp \| grep -E ":(80\|443) "` 是否显示 python3.11 在监听 |
| HTTPS 证书过期或报错 | `journalctl -u chronolens-cert -n 20`；确认 80 端口对外可达（续期走 HTTP-01） |
| Chrome 提示「不安全连接」 | 用 `https://47.101.176.229/`，或在提示页点「继续访问」 |
| 历史课堂打不开 | 看 `system/webapp_data/jobs/<id>/job.json` 的 `status`；服务重启时运行中的任务会被标记为失败并提示重新生成 |

### 8. Kokoro 本地配音（当前停用）

服务器上装好了依赖与模型，但实测**太慢，不启用**：2 vCPU 每次合成一段约 6 秒的讲稿需要 22–33 秒，一堂 5 分钟课（约 50 段）预计要 20 分钟以上（生成本来只要 1–2 分钟），会长期占满两个核。模型已改名停用：

```
/opt/chronolens/chronolens-kokoro/assets/model.disabled/    # 一旦改回 model/ 就会启用
```

实测数据（2026-12-23，Intel Xeon Platinum 2.5 GHz × 2，1.87 GB 内存）：
模型加载后常驻内存约 445 MB；9 段共用时 4 分 35 秒，每段 22–33 秒；合成期间 `/healthz` 仍约 20 ms，未 OOM（已加 2 GB swap）。

已做的准备（重新启用时直接可用）：
- `python3.11 -m pip install sherpa-onnx==2.0.4 numpy scipy lameenc==1.9.0`。若 `import sherpa_onnx` 报 `libonnxruntime.so: cannot open shared object file`，把 `/usr/local/lib/python3.11/site-packages/sherpa_onnx/lib/libonnxruntime.so` 复制到 `/usr/local/lib64/python3.11/site-packages/sherpa_onnx/lib/`。
- 模型文件来自 hf-mirror（`csukuangfj/kokoro-int8-multi-lang-v1_1`），5 个文件的 sha256 与 `chronolens-kokoro/references/checksums.json` 一致。
- 已建 `/swapfile`（2 GB，写入 `/etc/fstab`，`vm.swappiness=10`）。
- `voice.py` 用 `threading.Lock` 串行化合成的模型加载与推理；`server.py` 会把 `HISTFIG_KOKORO_CACHE` 作为语音缓存目录传给 histfig。

将来要启用的条件：服务器升级到 4 核以上，或只对短课使用。启用时先把 `model.disabled` 改回 `model`，并在 `chronolens-web.service` 里设 `HISTFIG_WEB_WORKERS=1` 与 `HISTFIG_KOKORO_CACHE=/opt/chronolens/system/webapp_data/kokoro-cache`，再跑一次
`python3.11 histfig/scripts/histfig.py check` 确认 `kokoro_model`、`kokoro_deps` 为 `true`。

## 三、安全与隐私

- API 密钥只存在服务器 `/root/.config/histfig/.env`（权限 600）或本地用户目录，不写入仓库、日志或任务产物。
- 生成的课件写入 `system/webapp_data/`，该目录已在 `.gitignore` 中；任务 id 由时间戳加随机后缀组成，不可枚举列表之外的产物。
- 页面没有账号体系，适合教学演示与小范围使用；如需公开给大量用户，建议前置反向代理并加限流，同时把 `HISTFIG_WEB_MAX_ACTIVE` 和 `HISTFIG_WEB_WORKERS` 按服务器内存（当前实例约 2 GB）调小。
- 不要提交 `system/data/cbdb.sqlite3`（562 MB / 裁剪版 154 MB，且受 CBDB 许可约束）。
