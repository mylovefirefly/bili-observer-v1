"""限速/退避逻辑单元测试。"""
import random

from app.sampler import compute_delay
from app import config


def test_normal_interval_jitter():
    for _ in range(200):
        d = compute_delay(60.0, 0)
        assert 60.0 * (1 + config.JITTER_MIN) <= d <= 60.0 * (1 + config.JITTER_MAX)


def test_backoff_sequence():
    rng = random.Random(42)
    d1 = compute_delay(60.0, 1, rng)
    assert 1.0 <= d1 <= 1.0 * (1 + config.JITTER_MAX)
    d2 = compute_delay(60.0, 2, rng)
    assert 2.0 <= d2 <= 2.0 * (1 + config.JITTER_MAX)
    d3 = compute_delay(60.0, 3, rng)
    assert 4.0 <= d3 <= 4.0 * (1 + config.JITTER_MAX)


def test_backoff_capped_at_max():
    rng = random.Random(7)
    for failures in range(7, 12):
        d = compute_delay(60.0, failures, rng)
        assert config.BACKOFF_MAX <= d <= config.BACKOFF_MAX * (1 + config.JITTER_MAX)