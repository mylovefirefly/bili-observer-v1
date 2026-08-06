"""导出格式：CSV（带 BOM，便于 Excel 打开中文）/ JSON。"""
import csv
import io
import json

CSV_HEADERS = ["时间", "播放量", "点赞", "收藏", "投币", "弹幕", "分享", "评论", "在线人数"]


def samples_to_csv(samples) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    for row in samples:
        writer.writerow([
            row["ts"], row["view"], row["like"], row["favorite"], row["coin"],
            row["danmaku"], row["share"], row["reply"], row["online"],
        ])
    return "\ufeff" + buf.getvalue()


def session_to_json(session, samples) -> str:
    return json.dumps({"session": session, "samples": samples}, ensure_ascii=False, indent=2)