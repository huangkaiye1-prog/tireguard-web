#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TireGuard TPMS — 网页实时数据桥接 / 模拟网关 (stdlib only)

用途：
1. 原样托管现有 index.html（复制自老板桌面“胎卫”）。
2. 实现页面已经约定的真实数据接口：
       GET /api/v1/vehicles/live
   页面打开方式：
       http://127.0.0.1:8765/?api=http://127.0.0.1:8765
3. 预留真实网关/树莓派/ESP32 上送接口：
       POST /api/v1/gateway/telemetry
   上送格式见 README_API_BRIDGE.md；同一份数据会立刻出现在页面上。

运行：
    python serve_tireguard_demo.py
可选：
    python serve_tireguard_demo.py --port 8765 --no-sim
"""
import argparse
import json
import math
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(HERE, "demo_state.json")
HTML_FILE = os.path.join(HERE, "index.html")

# 页面模拟种子 V1..V14 的轮位数（与 index.html 中 SEED 一致）
VEHICLE_WHEEL_COUNTS = {
    "V1": 10, "V2": 10, "V3": 6, "V4": 6, "V5": 10, "V6": 4, "V7": 10,
    "V8": 6, "V9": 4, "V10": 10, "V11": 4, "V12": 6, "V13": 10, "V14": 10,
}

LOCK = threading.Lock()
STATE = {}
SIM_ENABLED = True
RNG = random.Random(20261227)


def positions(n):
    """与页面 positions(n) 完全一致的轮位命名。"""
    arr = []
    for i in range(1, math.ceil(n / 2) + 1):
        arr.append("左%d" % i)
        if len(arr) < n:
            arr.append("右%d" % i)
    return arr


def make_vehicle(vid, n):
    """初始化一台车的模拟胎压/温度数据。"""
    base_p = 860.0 + (hash(vid) % 30) - 10.0   # kPa 绝压/近似表压，仅演示
    base_t = 43.0 + (hash(vid) % 5)
    sensors = []
    for pos in positions(n):
        sensors.append({
            "pos": pos,
            "press_kpa": round(base_p + RNG.uniform(-12, 12), 1),
            "temp_c": round(base_t + RNG.uniform(-1.5, 1.5), 1),
            "st": "ok",
            "batt": RNG.randint(78, 100),
        })
    # 两个可见的演示异常；真实网关上送时以网关计算为准
    alarm = None
    if vid == "V3":
        sensors[2]["press_kpa"] = 682.0
        alarm = {
            "alarm_type": "胎压过低", "alarm_pos": sensors[2]["pos"],
            "alarm_press_kpa": 682.0, "alarm_temp_c": sensors[2]["temp_c"],
            "alarm": "%s 胎压过低 6.82 bar，请检查轮胎" % sensors[2]["pos"],
        }
    if vid == "V5":
        sensors[3]["temp_c"] = 78.6
        alarm = {
            "alarm_type": "胎温过高", "alarm_pos": sensors[3]["pos"],
            "alarm_press_kpa": sensors[3]["press_kpa"],
            "alarm_temp_c": 78.6,
            "alarm": "右2 胎温过高 78.6℃，请靠边检查",
        }
    return {
        "vid": vid, "online": True, "ts": int(time.time() * 1000),
        "speed": 70 + (hash(vid) % 20),
        "odo_km": 1000 + (hash(vid) % 900),
        "sensors": sensors,
        "alarm": alarm,
    }


def init_state(use_saved=True):
    global STATE
    if use_saved and os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict) and saved:
                STATE = saved
                return
        except Exception:
            pass
    STATE = {vid: make_vehicle(vid, n) for vid, n in VEHICLE_WHEEL_COUNTS.items()}


def save_state():
    try:
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(STATE, f, ensure_ascii=False)
        os.replace(tmp, STATE_FILE)
    except Exception:
        pass


def simulate_step():
    """每次查询让数据轻微、平滑地变化（只用于没接真实网关的演示）。"""
    if not SIM_ENABLED:
        return
    with LOCK:
        now = int(time.time() * 1000)
        for vid, v in STATE.items():
            # 一旦某台车收到过真实网关 POST，就停止对它的模拟波动，
            # 由网关的 1s 推送驱动；剩余演示车继续演示用。
            if v.get("real"):
                continue
            for s in v.get("sensors", []):
                if vid == "V3" and s.get("press_kpa", 0) < 750:
                    s["press_kpa"] = round(max(660, s["press_kpa"] + RNG.uniform(-2, 1)), 1)
                    continue
                if vid == "V5" and s.get("temp_c", 0) > 74:
                    s["temp_c"] = round(min(82, s["temp_c"] + RNG.uniform(-0.3, 0.4)), 1)
                    continue
                s["press_kpa"] = round(s.get("press_kpa", 860) + RNG.uniform(-4, 4), 1)
                s["temp_c"] = round(s.get("temp_c", 43) + RNG.uniform(-0.4, 0.4), 1)
            v["ts"] = now
            if vid not in ("V3", "V5"):
                v["alarm"] = None


def alarm_from_sensors(vid):
    """真实网关没带 alarm 字段时，服务端可以做一层兜底告警（仅演示阈值）。"""
    for s in STATE.get(vid, {}).get("sensors", []):
        p = s.get("press_kpa", 0)
        t = s.get("temp_c", 0)
        if p and p < 750:
            return {"alarm_type": "胎压过低", "alarm_pos": s.get("pos", ""),
                    "alarm_press_kpa": p, "alarm_temp_c": t,
                    "alarm": "%s 胎压过低 %.2f bar，请检查轮胎" % (s.get("pos", ""), p / 100)}
        if t and t > 75:
            return {"alarm_type": "胎温过高", "alarm_pos": s.get("pos", ""),
                    "alarm_press_kpa": p, "alarm_temp_c": t,
                    "alarm": "%s 胎温过高 %.1f℃，请靠边检查" % (s.get("pos", ""), t)}
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "TireGuardDemo/1.0"

    def log_message(self, fmt, *args):
        print("[%s] %s" % (time.strftime("%H:%M:%S"), fmt % args))

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204, b"")

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        qs = parse_qs(url.query)
        if path in ("/", "/index.html"):
            try:
                with open(HTML_FILE, "rb") as f:
                    data = f.read()
                self._send(200, data, "text/html; charset=utf-8")
            except Exception as e:
                self._send(500, {"error": str(e)})
            return
        if path == "/api/v1/health":
            with LOCK:
                self._send(200, {"ok": True, "vehicles": len(STATE),
                                 "server_time": int(time.time() * 1000),
                                 "simulated": SIM_ENABLED})
            return
        if path == "/api/v1/vehicles/live":
            simulate_step()
            with LOCK:
                data = list(STATE.values())
                # 页面按 vid / plate 找车；这里返回全部，前端自动匹配
                if "vid" in qs:
                    data = [v for v in data if v.get("vid") in qs["vid"]]
                out = json.loads(json.dumps(data, ensure_ascii=False))
            self._send(200, out)
            return
        if path == "/api/v1/stream":
            # Server-Sent Events：每秒把最新车辆状态推给网页，网页不再等 10 秒轮询。
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            try:
                self.wfile.write(b"retry: 2000\n\n")
                self.wfile.flush()
                while True:
                    simulate_step()
                    with LOCK:
                        payload = json.dumps(list(STATE.values()), ensure_ascii=False)
                    self.wfile.write(("data: " + payload + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(1.0)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                return
        self._send(404, {"error": "not found", "path": path})

    def do_POST(self):
        url = urlparse(self.path)
        if url.path != "/api/v1/gateway/telemetry":
            self._send(404, {"error": "not found", "path": url.path})
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(n) if n else b"{}"
            payload = json.loads(body.decode("utf-8"))
        except Exception as e:
            self._send(400, {"ok": False, "error": "invalid json: %s" % e})
            return
        records = payload if isinstance(payload, list) else [payload]
        applied = 0
        with LOCK:
            for rec in records:
                if not isinstance(rec, dict):
                    continue
                vid = rec.get("vid") or rec.get("plate")
                if not vid:
                    continue
                # 只接受已有的演示车辆；真实启动时可用 plate 建立映射
                if vid not in STATE:
                    # 也允许按 plate 找
                    hit = next((k for k, v in STATE.items() if v.get("plate") == vid), None)
                    if not hit:
                        continue
                    vid = hit
                cur = STATE[vid]
                # 保留页面映射需要的字段；只覆盖网关实际给的字段
                if "online" in rec:
                    cur["online"] = bool(rec["online"])
                if "speed" in rec and isinstance(rec["speed"], (int, float)):
                    cur["speed"] = rec["speed"]
                if "odo_km" in rec and isinstance(rec["odo_km"], (int, float)):
                    cur["odo_km"] = rec["odo_km"]
                if "ts" in rec:
                    cur["ts"] = rec["ts"]
                else:
                    cur["ts"] = int(time.time() * 1000)
                cur["real"] = True
                if isinstance(rec.get("sensors"), list):
                    # 按轮位合并，而不是整体替换：网关可以只报发生了变化/单轮的数据，
                    # 也可以一次报全部轮位。这样不会把页面已有的 10 个轮位缩成 1 个。
                    existing = cur.get("sensors") or []
                    by_pos = {s.get("pos"): s for s in existing}
                    for s in rec["sensors"]:
                        if not isinstance(s, dict):
                            continue
                        item = {
                            "pos": s.get("pos", ""),
                            "press_kpa": float(s.get("press_kpa", s.get("p_kpa", 0)) or 0),
                            "temp_c": float(s.get("temp_c", s.get("t_c", 0)) or 0),
                            "st": s.get("st", "ok"),
                            "batt": s.get("batt"),
                        }
                        pos = item["pos"]
                        if pos in by_pos:
                            by_pos[pos].update(item)
                        else:
                            existing.append(item)
                            by_pos[pos] = item
                    cur["sensors"] = existing
                # 网关可带 alarm；没有的话服务端兜底按演示阈值生成
                if rec.get("alarm"):
                    cur["alarm"] = rec["alarm"] if isinstance(rec["alarm"], dict) else {
                        "alarm": str(rec.get("alarm")), "alarm_type": "异常",
                        "alarm_pos": "", "alarm_press_kpa": None, "alarm_temp_c": None,
                    }
                    # 给前端补上便于匹配的告警字段
                    if isinstance(rec.get("alarm"), dict):
                        cur["alarm"] = rec["alarm"]
                else:
                    cur["alarm"] = alarm_from_sensors(vid)
                applied += 1
        save_state()
        self._send(200, {"ok": True, "applied": applied, "server_time": int(time.time() * 1000)})


def main():
    global SIM_ENABLED
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8765")))
    ap.add_argument("--no-sim", action="store_true", help="关闭模拟波动（真实网关测试用）")
    args = ap.parse_args()
    SIM_ENABLED = not args.no_sim
    init_state(use_saved=args.no_sim)
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print("TireGuard demo bridge running at http://%s:%d" % (args.host, args.port))
    print("Web page: http://%s:%d/?api=http://%s:%d" % (args.host, args.port, args.host, args.port))
    print("Health:   http://%s:%d/api/v1/health" % (args.host, args.port))
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("stopping...")
        srv.server_close()


if __name__ == "__main__":
    main()
