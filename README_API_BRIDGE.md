# TireGuard TPMS 网页实时数据桥接（第一版）

这份目录把老板桌面上的 `胎卫/index.html` **原样复制**过来，并加了一个零依赖 Python 服务端。
目标：**不改原网页 UI**，先让网页从“本地模拟数据”切到“后端实时 API”，从而把链路跑通。

## 运行

```powershell
# 在 TireGuard_TPMS_V1\web 目录
python serve_tireguard_demo.py
```

然后浏览器打开：

```
http://127.0.0.1:8765/?api=http://127.0.0.1:8765
```

页面会显示实时数据源徽标（原页面已内置 `?api=` 支持）。登录可用页面的演示账号。

如果你用局域网里的手机/其他电脑访问：
```powershell
python serve_tireguard_demo.py --host 0.0.0.0
# 打开 http://<本机局域网IP>:8765/?api=http://<本机局域网IP>:8765
```
需要 Windows 防火墙允许 8765 端口。

## 已实现的接口

### 0. 实时推送（网页实时刷新）

```
GET /api/v1/stream
Accept: text/event-stream
```

Server-Sent Events，每 1 秒推送一次全部车辆的 JSON（与 `/api/v1/vehicles/live` 同结构）。
网页副本已经内置 EventSource 订阅：打开页面后数字会约每秒刷新一次，而不是等 10 秒轮询。
没有 SSE 支持时，原来的 10 秒轮询仍然保留作为兜底。

### 1. 网页现有约定（原 index.html 已写好调用逻辑）

```
GET /api/v1/vehicles/live
Authorization: Bearer <可选 token，本demo忽略>
```

返回数组，每个元素对应演示车辆 `V1..V14`：

```json
[
  {
    "vid": "V1",
    "online": true,
    "ts": 1798350000000,
    "speed": 82,
    "odo_km": 1234,
    "sensors": [
      {"pos":"左1","press_kpa":862.0,"temp_c":43.2,"st":"ok","batt":93}
    ],
    "alarm": null
  }
]
```

告警示例：

```json
"alarm": {
  "alarm_type":"胎压过低",
  "alarm_pos":"左3",
  "alarm_press_kpa":682.0,
  "alarm_temp_c":43.0,
  "alarm":"左3 胎压过低 6.82 bar，请检查轮胎"
}
```

页面 `dsApplyLive()` 会自动把 `press_kpa/100 → bar`、`temp_c → ℃` 写入现有车辆对象，并自动复用原有 ECharts/报警/界面。

### 2. 真实网关/ESP32/Raspberry Pi 上送

```
POST /api/v1/gateway/telemetry
Content-Type: application/json
```

```json
{
  "vid": "V1",
  "online": true,
  "ts": 1798350000000,
  "speed": 82,
  "odo_km": 1234,
  "sensors": [
    {"pos":"左1","press_kpa":862.0,"temp_c":43.2,"st":"ok","batt":93},
    {"pos":"右1","press_kpa":858.0,"temp_c":42.8,"st":"ok","batt":91}
  ]
}
```

- `vid` 用页面里已有的车 ID（V1..V14）即可直接映射；也可以给 `plate`，但当前演示状态里没有写入车牌映射，后续正式后端按 `gateway_id/plate` 匹配。
- 网关若传了 `alarm` 就用网关的；不传时服务端按演示阈值（<750kPa 低压、>75℃ 高温）兜底生成 `alarm` 给页面。
- 上送后下一次网页轮询（默认10秒）会显示新数据；服务端会把状态保存到 `demo_state.json`。

### 3. 健康检查

```
GET /api/v1/health
```

返回 `{"ok":true,"vehicles":14,...}`。

## 现在这条链路验证了什么

`浏览器页面（原 UI） ← HTTP/JSON ← Python演示后端 ← 模拟数据 / 手工 POST /api/v1/gateway/telemetry`

**下一步真实接入时**：
1. 传感器板 → 433 → 网关（ESP32-S3）；
2. 网关把同一份 `sensors[]` JSON POST 到 `/api/v1/gateway/telemetry`；
3. 网页不变，仍轮询 `/api/v1/vehicles/live`。

## 限制

- 这是**本机演示桥**，不是生产后端；没有真正登录鉴权、数据库、多租户、历史存储、HTTPS。
- 页面仍用 localStorage 演示登录；`token` 可选、当前不校验。
- 当前 `vid` 是页面演示 ID（V1..V14）；真实车辆需要新的 `vehicle` 管理接口/绑定网关→车辆→轮位；下一步可做。
- 页面还引用 CDN 的 ECharts/字体；没网时图表会缺失但数据徽标/数字仍工作。
- 没接真实网关前，数据是模拟的；网关/手机/网页显示同源后，`sensors` 才是真实读数。

## WiFi 连接怎么接

1. **网页/手机走 WiFi**：把服务端 `--host 0.0.0.0` 启动，手机和电脑连同一个路由器 WiFi，
   手机浏览器打开 `http://<电脑局域网IP>:8765/?api=http://<电脑局域网IP>:8765`。
   如果手机打不开，需要在 Windows 防火墙允许 Python/8765 端口。
2. **网关 ESP32-S3 走 WiFi**：网关连接同一个路由器 WiFi，然后每秒 HTTP POST 到
   `http://<电脑局域网IP>:8765/api/v1/gateway/telemetry`；示例程序见
   `gateway_wifi_esp32_example.ino`。传感器板本身没有 WiFi，WiFi 在网关 ESP32-S3 上。
