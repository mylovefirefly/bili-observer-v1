"""每个观测会话的异步采样循环：限速、随机抖动、指数退避、连续失败自动暂停。"""
import asyncio
import logging
import random

from . import config
from .bilibili import BilibiliClient
from .db import DB, now_iso

logger = logging.getLogger(__name__)


def compute_delay(interval_seconds: float, failures: int, rng=random) -> float:
    """计算下一次请求前的等待秒数。

    - 正常采样：interval 附加 5%~10% 随机抖动；
    - 失败退避：1s → 2s → 4s … 上限 60s，同样附加少量抖动。
    """
    if failures:
        delay = min(config.BACKOFF_MAX, config.BACKOFF_BASE * (2 ** (failures - 1)))
        delay *= rng.uniform(1.0, 1.0 + config.JITTER_MAX)
    else:
        delay = interval_seconds * rng.uniform(1.0 + config.JITTER_MIN, 1.0 + config.JITTER_MAX)
    return delay


class SamplerManager:
    def __init__(self, db: DB):
        self.db = db
        self._tasks: dict[int, asyncio.Task] = {}
        self._paused: dict[int, asyncio.Event] = {}
        self._ws: dict[int, set] = {}

    # ---- WebSocket 推送 ----
    def register_ws(self, session_id: int, ws) -> None:
        self._ws.setdefault(session_id, set()).add(ws)

    def unregister_ws(self, session_id: int, ws) -> None:
        self._ws.get(session_id, set()).discard(ws)

    async def broadcast(self, session_id: int, payload: dict) -> None:
        dead = []
        for ws in list(self._ws.get(session_id, set())):
            try:
                await ws.send_json(payload)
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self._ws.get(session_id, set()).discard(ws)

    # ---- 生命周期 ----
    def start(self, session_id: int, bvid: str, aid: int, cid: int) -> None:
        existing = self._tasks.get(session_id)
        if existing and not existing.done():
            return
        self._paused[session_id] = asyncio.Event()
        self._paused[session_id].set()
        self._tasks[session_id] = asyncio.create_task(self._run(session_id, bvid, aid, cid))

    async def set_paused(self, session_id: int, paused: bool) -> None:
        session = self.db.get_session(session_id)
        if not session or session["status"] not in ("running", "paused"):
            return
        if paused:
            self._paused[session_id].clear()
            self.db.set_status(session_id, "paused")
        else:
            self._paused[session_id].set()
            self.db.set_status(session_id, "running")

    def stop(self, session_id: int) -> None:
        task = self._tasks.get(session_id)
        if task and not task.done():
            task.cancel()
        self.db.set_status(session_id, "stopped")
        self._paused.pop(session_id, None)

    async def shutdown(self) -> None:
        for session_id in list(self._tasks.keys()):
            task = self._tasks[session_id]
            if task and not task.done():
                task.cancel()
        for task in list(self._tasks.values()):
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        for session_id in list(self._tasks.keys()):
            session = self.db.get_session(session_id)
            if session and session["status"] == "running":
                self.db.set_status(session_id, "stopped")
        self._tasks.clear()
        self._paused.clear()

    # ---- 采样循环 ----
    async def _run(self, session_id: int, bvid: str, aid: int, cid: int) -> None:
        client = BilibiliClient()
        failures = 0
        try:
            await client.prime()
            while True:
                await self._paused[session_id].wait()
                session = self.db.get_session(session_id)
                interval = session["interval_seconds"] if session else config.DEFAULT_INTERVAL_SECONDS
                delay = compute_delay(interval, failures)
                try:
                    await asyncio.sleep(delay)
                except asyncio.CancelledError:
                    raise
                if not self._paused[session_id].is_set():
                    continue  # 睡眠期间被暂停，重新等待
                try:
                    view = await client.fetch_view(bvid)
                    online = await client.fetch_online(aid, cid, bvid)
                    stat = view.get("stat") or {}
                    stats = {
                        "view": stat.get("view"),
                        "like": stat.get("like"),
                        "favorite": stat.get("favorite"),
                        "coin": stat.get("coin"),
                        "danmaku": stat.get("danmaku"),
                        "share": stat.get("share"),
                        "reply": stat.get("reply"),
                        "online": online,
                    }
                    ts = now_iso()
                    self.db.insert_sample(session_id, ts, stats)
                    failures = 0
                    await self.broadcast(session_id, {"type": "sample", "data": {"ts": ts, **stats}})
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    failures += 1
                    logger.warning("session %s 采样失败（第 %s 次）: %s", session_id, failures, exc)
                    if failures >= config.MAX_CONSECUTIVE_FAILURES:
                        self.db.set_status(session_id, "error", last_error=str(exc)[:500])
                        await self.broadcast(
                            session_id, {"type": "status", "data": self.db.get_session(session_id)}
                        )
                        return
        finally:
            await client.close()