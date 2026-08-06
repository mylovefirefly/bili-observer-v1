# B 站视频实时数据观测站（PWA · 本机运行 · 零登录）

输入视频 **BV 号 / 完整链接 / b23.tv 短链**，即可按自选时间间隔（5 秒 ~ 1 小时）
持续观测并实时绘图：**播放量、点赞、收藏、投币、弹幕数、分享、评论、在线观看人数**。

- 手机、电脑、网页三端一套代码（PWA），电脑浏览器可“安装为应用”，手机可“添加到主屏幕”。
- 全程**零登录**，只使用游客 Cookie + 受控请求频率，从根本上避免账号被封。
- 观测历史保存在本地 SQLite，支持回看与导出 CSV / JSON（CSV 带 BOM，Excel 直接打开不乱码）。

## 快速开始（Windows）

双击 `start.bat`，脚本会自动创建虚拟环境、安装依赖并启动服务，浏览器自动打开
`http://127.0.0.1:8000`。控制台会同时打印局域网地址（如 `http://192.168.x.x:8000`），
手机连同一 WiFi 访问该地址即可使用。

## 快速开始（macOS / Linux）

```bash
chmod +x start.sh
./start.sh
```

## 手动启动

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Windows
.venv/bin/pip install -r requirements.txt       # macOS/Linux
.venv/Scripts/python -m app.main                # Windows
.venv/bin/python -m app.main                    # macOS/Linux
```

## 使用说明

1. 粘贴视频链接或 BV 号（支持 `https://www.bilibili.com/video/BV...` 与 `https://b23.tv/...`）。
2. 选择观测间隔（默认 1 分钟，最短 5 秒）。
3. 点击「开始观测」，图表即开始随时间滚动；可随时暂停 / 继续 / 停止。
4. 上方信息条实时显示：当前现实时间、已观测时长、采样点数、下次采样倒计时。
5. 每项数据（播放/点赞/收藏/投币/弹幕/分享/评论/在线人数）**独立一张卡片小图**，卡片头部标注**实时变化率**（每分钟增减），下方显示较上次、较开始的变化。
6. 底部「历史观测」可回看任一会话、导出 CSV/JSON 或删除记录。

## 技术实现

- 后端：Python + FastAPI + SQLite + WebSocket，单进程零依赖外部服务。
- 数据接口（均为公开接口，无需登录）：
  - `https://api.bilibili.com/x/web-interface/view?bvid=...` → 播放/点赞/收藏/投币/弹幕/分享/评论
  - `https://api.bilibili.com/x/player/online/total?aid=...&cid=...` → 在线观看人数
- 防封号策略：
  - 纯游客模式，不登录、不携带任何账号凭据；
  - 请求头模拟真实浏览器（UA / Referer / Accept-Language）；
  - 首次访问 B 站首页获取 `buvid3` 游客 Cookie 并维持会话；
  - 最小采样间隔 5 秒 + 每次间隔附加 5%~10% 随机抖动；
  - 失败指数退避（1s→2s→…上限 60s），连续 5 次失败自动暂停并在界面提示；
  - 不做并发批量抓取，停止观测即停止请求。

## 常见问题

- **播放量等数值长时间不变？** B 站接口存在缓存，秒级间隔下数值可能保持不变，属正常现象。
- **“连续采样失败，已自动暂停”？** 多为网络波动或 B 站临时风控，稍后点「继续」即可。
- **手机访问不了？** 确认手机与电脑在同一 WiFi，且系统防火墙放行 8000 端口。
- **换端口？** 设置环境变量 `BILI_OBSERVER_PORT=9000` 后启动。

## 测试

```bash
.venv/Scripts/python -m pip install -r requirements-dev.txt   # 安装 pytest
.venv/Scripts/python -m pytest tests/ -v                       # 单元测试
.venv/Scripts/python scripts/smoke_test.py                     # 联网冒烟测试
```

## 目录结构

```
bili-observer/
├── app/               # 后端：main(API/WS) / bilibili(抓取) / sampler(采样) / db / export / config
├── frontend/          # 前端源码：Vue3 + Vite + ECharts + PWA
├── static/            # 前端构建产物（由 vite build 生成，后端直接托管）
├── tests/             # 单元测试
├── scripts/           # 冒烟测试脚本
├── data/              # SQLite 数据库（自动创建）
├── start.bat / start.sh / requirements.txt / README.md
```

> 免责声明：本工具仅供学习与个人数据分析使用，请勿用于高频抓取或商业用途；请遵守 B 站用户协议与当地法律法规。

## 如何分享给他人使用

**方式一：同一 WiFi 局域网内直接访问（推荐，无需安装）**
- 保持本程序运行，把地址 `http://192.168.31.164:8000` 发给同一网络下的手机 / 电脑，对方用浏览器打开即可使用（手机可「添加到主屏幕」变成 App）。
- 前提：你的电脑保持开机、服务保持运行；双方在同一 WiFi。
- 防火墙如弹出提示请选择「允许访问」，即可放行 8000 端口。

**方式二：把整个应用发给对方，让对方在自己电脑上运行**
- 发送 `bili-observer.zip` 给其他人。
- 对方电脑需安装 Python 3.10+（https://www.python.org 下载，安装时勾选 "Add Python to PATH"）。
- 解压后双击 `start.bat`，首次运行会自动安装依赖（需联网，约 1 分钟），然后自动打开浏览器。
- 前端已预构建，对方不需要安装 Node。

**说明**：本应用默认在本机/局域网运行，数据保存在运行它的那台电脑上；不建议直接把服务暴露到公网（易触发 B 站风控）。如需公网部署请另行规划。
