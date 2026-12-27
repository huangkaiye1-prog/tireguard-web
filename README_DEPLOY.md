# 把 TireGuard 实时网页部署成“不过期”的固定网站

当前 Serveo/Cloudflare Quick Tunnel 都是**临时地址**：电脑休眠、断网、进程退出或服务回收后地址就会失效。
要“不过期”，必须把 `TireGuard_TPMS_V1/web` 放到一个长期在线的服务器/平台上。
后端是 `serve_tireguard_demo.py`（Python 标准库 + SSE 实时推送），静态页面是 `index.html`。

## 方案 A：Render 免费（有固定 `*.onrender.com` 地址）

适合先做演示/验收：

1. 把 `TireGuard_TPMS_V1/web` 放到一个 GitHub 仓库（private 也可以）；
2. 注册/登录 <https://render.com> → New → Web Service → 连接该仓库；
3. 设定：
   - Root Directory：`TireGuard_TPMS_V1/web`（或仓库根目录直接指向该目录）
   - Runtime：Python（如无 Python runtime 可用 Docker：选 Docker，Dockerfile 已给出）
   - Build Command：`pip install -r requirements.txt`
   - Start Command：`python serve_tireguard_demo.py --host 0.0.0.0 --port $PORT`
   - 实例类型：Free
4. 部署完成后得到固定地址，例如：
   `https://tireguard-demo.onrender.com`
   打开：`https://tireguard-demo.onrender.com/?api=https://tireguard-demo.onrender.com`

注意：
- Render 免费实例空闲约 15 分钟会休眠，第一次打开要等它唤醒（约几十秒）；**URL 本身不变**；
- 免费实例资源有限，SSE 长连接占用一个实例连接；演示够用；
- 用 `render.yaml` 时按仓库结构把 `rootDir` 调整正确（若仓库根不是 `TireGuard_TPMS_V1`，去掉/改 `rootDir`）。

## 方案 B：云服务器（最稳定，推荐正式测试）

随便一台阿里云/腾讯云/轻量应用服务器，Ubuntu 22.04/24.04：

```bash
# 1) 上传整个 TireGuard_TPMS_V1/web 目录到 /opt/tireguard/web
sudo apt update && sudo apt install -y python3
cd /opt/tireguard/web
python3 serve_tireguard_demo.py --host 0.0.0.0 --port 8765
```

或 Docker：

```bash
cd /opt/tireguard/web
docker build -t tireguard-web .
docker run -d --restart always --name tireguard-web -p 8765:8765 tireguard-web
```

安全组/防火墙放行 TCP 8765；访问 `http://<服务器公网IP>:8765`。
网页地址：`http://<服务器公网IP>:8765/?api=http://<服务器公网IP>:8765`

想用 HTTPS + 域名：Nginx 反代到 127.0.0.1:8765，申请证书；注意 SSE 需要：
`proxy_buffering off; proxy_read_timeout 3600s;`。也可以以后用 Caddy 自动证书。

**重要**：服务器上不要用无鉴权的演示服务直接对公网长期开放真实数据；目前只有模拟数据。
接真实数据前要加 token/账号鉴权、HTTPS、数据库。

## 这套代码的固定运行方式（任何平台通用）

```bash
HOST=0.0.0.0 PORT=10000 python serve_tireguard_demo.py
```

环境变量 `HOST` / `PORT` 已被服务端支持（云平台通常注入 `PORT`）。
接口：
- `GET /api/v1/stream`（SSE，1 秒推送）
- `GET /api/v1/vehicles/live`（10 秒轮询兜底）
- `POST /api/v1/gateway/telemetry`（ESP32/网关上报）
- `GET /api/v1/health`

## 网页的 `?api=` 地址

把网页放到固定域名后，`api` 也必须是那个固定域名（不能用 127.0.0.1）：

```
https://你的域名/?api=https://你的域名
```

如果需要更简单的固定网址，可以在 `index.html` 的 `initDS()` 里把默认 `base` 改为固定域名；现在为了保留模拟/真实切换，仍用 `?api=`。
