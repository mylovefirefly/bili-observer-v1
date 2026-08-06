"""全局配置。"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "observe.db"
STATIC_DIR = BASE_DIR / "static"

API_BASE = "https://api.bilibili.com"

# 采样间隔（秒）
MIN_INTERVAL_SECONDS = 5.0
MAX_INTERVAL_SECONDS = 3600.0
DEFAULT_INTERVAL_SECONDS = 60.0

# 防封号参数：间隔附加 5%~10% 随机抖动；失败指数退避 1s→2s→…上限 60s；连续失败上限
JITTER_MIN = 0.05
JITTER_MAX = 0.10
BACKOFF_BASE = 1.0
BACKOFF_MAX = 60.0
MAX_CONSECUTIVE_FAILURES = 5

# 服务
HOST = "0.0.0.0"
PORT = int(os.environ.get("BILI_OBSERVER_PORT", "8000"))
REQUEST_TIMEOUT = 15.0