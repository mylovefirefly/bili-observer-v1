"""B 站公开接口客户端（零登录、游客模式）。

所有请求都模拟真实浏览器，使用游客 Cookie（buvid3 等），
不携带、不登录任何账号凭据，从根本上避免账号被封。
"""
import re

import httpx

from . import config

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
BV_RE = re.compile(r"BV[0-9A-Za-z]{10}")


class InputError(ValueError):
    """输入无法解析为视频。"""


class ShortLinkNeeded(InputError):
    """输入是 b23.tv 短链，需要联网跳转解析。"""

    def __init__(self, url: str):
        super().__init__("短链需要联网解析")
        self.url = url


class BiliError(RuntimeError):
    """B 站接口返回业务错误。"""


def parse_bvid(text: str) -> str:
    """本地解析输入：BV 号 / 完整视频链接 / b23.tv 短链（短链抛 ShortLinkNeeded）。"""
    text = (text or "").strip()
    if not text:
        raise InputError("请输入视频 BV 号或链接")
    if "b23.tv" in text:
        raise ShortLinkNeeded(text)
    m = BV_RE.search(text)
    if m:
        return m.group(0)
    raise InputError("无法识别的输入：请粘贴 BV 号（如 BV1xx411c7mD）或 B 站视频链接")


async def resolve_short_link(url: str) -> str:
    """跟随 b23.tv 短链跳转，返回最终视频 BV 号。"""
    async with httpx.AsyncClient(
        follow_redirects=True,
        timeout=config.REQUEST_TIMEOUT,
        headers={"User-Agent": UA},
    ) as client:
        resp = await client.get(url)
        m = BV_RE.search(str(resp.url))
        if not m:
            raise InputError("短链未能解析出视频 BV 号，请直接粘贴完整链接")
        return m.group(0)


class BilibiliClient:
    """游客客户端：模拟浏览器请求，并自动维持 buvid3 等游客 Cookie。"""

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(
            headers={
                "User-Agent": UA,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
            timeout=httpx.Timeout(config.REQUEST_TIMEOUT),
            follow_redirects=True,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def prime(self) -> None:
        """访问 B 站首页，取得 buvid3 等游客 Cookie（httpx 自动存入 CookieJar）。"""
        await self._client.get("https://www.bilibili.com/")

    async def _get_json(self, url: str, referer: str) -> dict:
        resp = await self._client.get(url, headers={"Referer": referer})
        resp.raise_for_status()
        try:
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise BiliError(f"接口返回非 JSON：HTTP {resp.status_code}") from exc
        if payload.get("code") != 0:
            msg = payload.get("message") or payload.get("msg") or "未知错误"
            raise BiliError(f"B 站接口错误：{msg}")
        return payload.get("data") or {}

    async def fetch_view(self, bvid: str) -> dict:
        """视频统计数据：播放/点赞/收藏/投币/弹幕/分享/评论 + 标题/UP主/aid/cid。"""
        url = f"{config.API_BASE}/x/web-interface/view?bvid={bvid}"
        return await self._get_json(url, referer=f"https://www.bilibili.com/video/{bvid}")

    async def fetch_online(self, aid, cid, bvid: str) -> int | None:
        """在线观看人数；失败返回 None（不中断观测）。"""
        if not aid or not cid:
            return None
        url = f"{config.API_BASE}/x/player/online/total?aid={aid}&cid={cid}"
        try:
            data = await self._get_json(url, referer=f"https://www.bilibili.com/video/{bvid}")
            total = data.get("total")
            if total is None:
                return None
            return int(total)
        except Exception:  # noqa: BLE001
            return None