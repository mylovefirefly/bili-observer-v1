"""导出格式单元测试（使用临时 SQLite）。"""
import csv
import io
import json

from app.db import DB, now_iso
from app.export import samples_to_csv, session_to_json


def _make_db(tmp_path):
    d = DB(tmp_path / "test.db")
    sid = d.create_session(bvid="BV1GJ411x7h7", interval_seconds=10, aid=1, cid=2, title="测试视频", owner="UP主")
    d.insert_sample(sid, now_iso(), {
        "view": 100, "like": 5, "favorite": 2, "coin": 1,
        "danmaku": 3, "share": 4, "reply": 6, "online": 7,
    })
    d.insert_sample(sid, now_iso(), {
        "view": 110, "like": 6, "favorite": 2, "coin": 1,
        "danmaku": 3, "share": 4, "reply": 7, "online": None,
    })
    return d, sid


def test_csv_export(tmp_path):
    d, sid = _make_db(tmp_path)
    samples = d.list_samples(sid)
    text = samples_to_csv(samples)
    assert text.startswith("\ufeff")  # BOM，Excel 打开不乱码
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert rows[0] == ["时间", "播放量", "点赞", "收藏", "投币", "弹幕", "分享", "评论", "在线人数"]
    assert len(rows) == 3
    assert rows[1][1] == "100" and rows[1][8] == "7"
    assert rows[2][8] == ""  # online 为 None 时导出空


def test_json_export(tmp_path):
    d, sid = _make_db(tmp_path)
    session = d.get_session(sid)
    samples = d.list_samples(sid)
    data = json.loads(session_to_json(session, samples))
    assert data["session"]["title"] == "测试视频"
    assert len(data["samples"]) == 2
    assert data["samples"][0]["view"] == 100