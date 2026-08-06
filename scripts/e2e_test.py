"""端到端测试：针对本机运行中的服务，验证 启动→采样→WebSocket→导出→暂停/停止→异常输入。

用法：先启动服务（python -m app.main），再运行 python scripts/e2e_test.py
"""
import asyncio
import json
import time

import httpx
import websockets

BASE = "http://127.0.0.1:8000"


async def main():
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(BASE + "/api/health")
        r.raise_for_status()
        print("health:", r.json())

        # 1) 正常启动
        r = await c.post(BASE + "/api/observe/start", json={"input": "BV1GJ411x7h7", "interval": 5})
        if r.status_code != 200:
            print("start failed:", r.status_code, r.text)
            raise SystemExit(1)
        s = r.json()
        sid = s["id"]
        print("session:", sid, "|", s.get("title"), "| status:", s["status"])

        # 2) WebSocket 实时推送
        got = []
        async with websockets.connect(f"ws://127.0.0.1:8000/ws/observe/{sid}") as ws:
            deadline = time.time() + 25
            while time.time() < deadline and len(got) < 3:
                try:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
                except asyncio.TimeoutError:
                    break
                if msg.get("type") == "sample":
                    got.append(msg["data"])
                    print("ws sample:", msg["data"]["ts"], "view=", msg["data"]["view"], "online=", msg["data"]["online"])
        print("ws samples received:", len(got))
        assert len(got) >= 1

        # 3) 数据库与详情
        r = await c.get(f"{BASE}/api/sessions/{sid}")
        r.raise_for_status()
        detail = r.json()
        print("samples in db:", len(detail["samples"]))
        assert len(detail["samples"]) >= 2

        # 4) 导出
        r = await c.get(f"{BASE}/api/sessions/{sid}/export?format=csv")
        r.raise_for_status()
        lines = r.text.splitlines()
        print("csv header:", lines[0].lstrip("\ufeff"))
        assert lines[0].lstrip("\ufeff").startswith("时间")
        r = await c.get(f"{BASE}/api/sessions/{sid}/export?format=json")
        r.raise_for_status()
        assert len(r.json()["samples"]) >= 2
        print("export ok")

        # 5) 暂停 / 继续 / 停止
        r = await c.post(BASE + "/api/observe/pause", json={"id": sid, "paused": True})
        r.raise_for_status()
        print("paused ->", r.json()["status"])
        r = await c.post(BASE + "/api/observe/pause", json={"id": sid, "paused": False})
        r.raise_for_status()
        print("resumed ->", r.json()["status"])
        await asyncio.sleep(1)
        r = await c.post(BASE + "/api/observe/stop", json={"id": sid})
        r.raise_for_status()
        print("stopped ->", r.json()["status"])

        # 6) 异常输入
        r = await c.post(BASE + "/api/observe/start", json={"input": "not-a-video", "interval": 5})
        print("invalid input ->", r.status_code, r.json().get("detail"))
        assert r.status_code == 400

        # 7) 不存在的视频
        r = await c.post(BASE + "/api/observe/start", json={"input": "BV1GJ411x7h8", "interval": 5})
        print("bad bv ->", r.status_code, r.json().get("detail"))
        assert r.status_code in (400, 502)

        # 8) 会话列表
        r = await c.get(BASE + "/api/sessions")
        r.raise_for_status()
        print("sessions count:", len(r.json()))

        print("E2E TEST PASSED [OK]")


if __name__ == "__main__":
    asyncio.run(main())