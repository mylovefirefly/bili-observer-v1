"""B 站视频实时数据观测站 —— FastAPI 后端。

提供观测会话的创建 / 暂停 / 停止 / 查询 / 删除 / 导出，
并通过 WebSocket 实时推送采样点；静态前端（PWA）由 /static 提供。
"""
import logging
import os
import socket
import threading
import webbrowser
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config
from .bilibili import BilibiliClient, BiliError, InputError, ShortLinkNeeded, parse_bvid, resolve_short_link
from .db import DB, now_iso
from .export import samples_to_csv, session_to_json
from .sampler import SamplerManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("bili-observer")

db = DB()
manager = SamplerManager(db)


class StartRequest(BaseModel):
    input: str
    interval: float = Field(default=config.DEFAULT_INTERVAL_SECONDS)


class IdRequest(BaseModel):
    id: int


class PauseRequest(BaseModel):
    id: int
    paused: bool


def _clamp_interval(value: float) -> float:
    return max(config.MIN_INTERVAL_SECONDS, min(config.MAX_INTERVAL_SECONDS, float(value)))


def _stats_from_view(view: dict, online) -> dict:
    stat = view.get("stat") or {}
    return {
        "view": stat.get("view"),
        "like": stat.get("like"),
        "favorite": stat.get("favorite"),
        "coin": stat.get("coin"),
        "danmaku": stat.get("danmaku"),
        "share": stat.get("share"),
        "reply": stat.get("reply"),
        "online": online,
    }


def _open_browser():
    if os.environ.get("BILI_NO_OPEN"):
        return
    try:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{config.PORT}")).start()
    except Exception:  # noqa: BLE001
        pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _open_browser()
    yield
    await manager.shutdown()
    db.close()


app = FastAPI(title="B 站视频实时数据观测站", version="1.0.0", lifespan=lifespan)


@app.get("/api/health")
async def health():
    return {"ok": True, "now": now_iso(), "version": "1.0.0"}


@app.post("/api/observe/start")
async def start_observe(req: StartRequest):
    try:
        try:
            bvid = parse_bvid(req.input)
        except ShortLinkNeeded as exc:
            bvid = await resolve_short_link(exc.url)
        interval = _clamp_interval(req.interval)
        client = BilibiliClient()
        try:
            await client.prime()
            view = await client.fetch_view(bvid)
            online = await client.fetch_online(view.get("aid"), view.get("cid"), bvid)
        finally:
            await client.close()

        session_id = db.create_session(
            bvid=bvid,
            interval_seconds=interval,
            aid=view.get("aid"),
            cid=view.get("cid"),
            title=view.get("title"),
            owner=(view.get("owner") or {}).get("name"),
        )
        ts = now_iso()
        db.insert_sample(session_id, ts, _stats_from_view(view, online))
        manager.start(session_id, bvid, view.get("aid"), view.get("cid"))
        session = db.get_session(session_id)
        await manager.broadcast(session_id, {"type": "status", "data": session})
        return session
    except InputError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except BiliError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("启动观测失败")
        raise HTTPException(status_code=500, detail=f"启动失败：{exc}") from exc


@app.post("/api/observe/stop")
async def stop_observe(req: IdRequest):
    session = db.get_session(req.id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    manager.stop(req.id)
    session = db.get_session(req.id)
    await manager.broadcast(req.id, {"type": "status", "data": session})
    return session


@app.post("/api/observe/pause")
async def pause_observe(req: PauseRequest):
    session = db.get_session(req.id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    await manager.set_paused(req.id, req.paused)
    session = db.get_session(req.id)
    await manager.broadcast(req.id, {"type": "status", "data": session})
    return session


@app.get("/api/sessions")
async def list_sessions():
    return db.list_sessions()


@app.get("/api/sessions/{session_id}")
async def get_session(session_id: int):
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    session["samples"] = db.list_samples(session_id)
    return session


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: int):
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    manager.stop(session_id)
    db.delete_session(session_id)
    return {"ok": True}


@app.get("/api/sessions/{session_id}/export")
async def export_session(session_id: int, format: str = "csv"):
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="会话不存在")
    samples = db.list_samples(session_id)
    filename = f"bili-video-{session_id}"
    if format == "json":
        return Response(
            session_to_json(session, samples),
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}.json"'},
        )
    if format != "csv":
        raise HTTPException(status_code=400, detail="format 仅支持 csv 或 json")
    return Response(
        samples_to_csv(samples),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
    )


@app.websocket("/ws/observe/{session_id}")
async def ws_observe(websocket: WebSocket, session_id: int):
    await websocket.accept()
    session = db.get_session(session_id)
    if not session:
        await websocket.send_json({"type": "error", "data": "会话不存在"})
        await websocket.close()
        return
    manager.register_ws(session_id, websocket)
    try:
        await websocket.send_json(
            {"type": "init", "data": {"session": session, "samples": db.list_samples(session_id)}}
        )
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    finally:
        manager.unregister_ws(session_id, websocket)


# 静态前端（最后挂载，避免覆盖 API / WebSocket 路由）
if config.STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="static")


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:  # noqa: BLE001
        return "127.0.0.1"


if __name__ == "__main__":
    import uvicorn

    print("=" * 60)
    print("  B 站视频实时数据观测站")
    print(f"  本机访问:      http://127.0.0.1:{config.PORT}")
    print(f"  手机访问(同一WiFi): http://{lan_ip()}:{config.PORT}")
    print("=" * 60)
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, log_level="info")