"""集成冒烟测试：真实调用 B 站公开接口，验证数据采集链路（需联网）。

用法：python scripts/smoke_test.py
可选环境变量 BILI_SMOKE_BV 指定测试视频。
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.bilibili import BilibiliClient, parse_bvid  # noqa: E402


async def main():
    bvid = os.environ.get("BILI_SMOKE_BV", "BV1GJ411x7h7")
    parsed = parse_bvid(bvid)
    print("解析 bvid:", parsed)
    client = BilibiliClient()
    try:
        await client.prime()
        view = await client.fetch_view(parsed)
        online = await client.fetch_online(view["aid"], view["cid"], parsed)
        stat = view["stat"]
        print("标题:", view.get("title"))
        print("UP主:", (view.get("owner") or {}).get("name"))
        print("aid/cid:", view.get("aid"), view.get("cid"))
        print("播放/点赞/收藏/投币/弹幕/分享/评论:",
              stat["view"], stat["like"], stat["favorite"], stat["coin"],
              stat["danmaku"], stat["share"], stat["reply"])
        print("在线人数:", online)
        assert stat["view"] > 0, "播放量解析异常"
        print("smoke test passed [OK]")
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())