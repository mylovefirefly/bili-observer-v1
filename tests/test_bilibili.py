"""输入解析单元测试。"""
import pytest

from app.bilibili import InputError, ShortLinkNeeded, parse_bvid


def test_bv_direct():
    assert parse_bvid("BV1GJ411x7h7") == "BV1GJ411x7h7"


def test_bv_with_whitespace():
    assert parse_bvid("  BV1GJ411x7h7  ") == "BV1GJ411x7h7"


def test_full_video_url():
    url = "https://www.bilibili.com/video/BV1GJ411x7h7?p=1&spm_id_from=333.999.0.0"
    assert parse_bvid(url) == "BV1GJ411x7h7"


def test_mobile_url():
    assert parse_bvid("https://m.bilibili.com/video/BV1GJ411x7h7") == "BV1GJ411x7h7"


def test_share_url_contains_bv():
    url = "https://www.bilibili.com/video/BV1GJ411x7h7/?share_source=copy_web&vd_source=abc"
    assert parse_bvid(url) == "BV1GJ411x7h7"


def test_short_link_requires_resolve():
    with pytest.raises(ShortLinkNeeded):
        parse_bvid("https://b23.tv/abc123XYZ")


def test_invalid_inputs():
    with pytest.raises(InputError):
        parse_bvid("")
    with pytest.raises(InputError):
        parse_bvid("   ")
    with pytest.raises(InputError):
        parse_bvid("hello world")
    with pytest.raises(InputError):
        parse_bvid("BV1234567")  # 长度不对