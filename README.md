# MatrixPlanet

<img src="matrixplanet/assets/icon-128.png" width="88" align="right">

**把 Todoist 放到 3.5 寸 USB 副屏上。** 基于 PySide6 的桌面程序，支持 macOS /
Windows / Linux，通过 libusb 直接驱动 CH552 方案的 320×480 小屏（协议见
[matrixplanet-lcd](https://github.com/yuge-hk/matrixplanet-lcd)）。

![预览](docs/preview.png)

![设置界面](docs/ui.png)

## 功能

* **Todoist 今日视图**：逾期 + 今天，按紧急程度排序，显示项目、时间、优先级
* **行情**：A 股 / 港股 / 美股（腾讯）+ 加密货币（Binance），每屏 4 条自动翻页
* **天气**：中国天气网数据，支持城市名或城市代码
* **倒计时 / 月相 / 系统监控 / 正在播放**：更多常驻画面
* **画面设置**：右键任意画面 → 自选代码、代理、样式……带实时预览，即改即生效
* **设为当前显示**：右键画面可直接跳过去，不用等轮播
* **可配置轮播**：顺序、每屏停留秒数都能改；关闭轮播只显示第一屏
* **场景插件**：把 `py` 文件丢进配置目录就能加自己的画面
* **托盘常驻**：显示设置 / 暂停 / 亮度 / 立即刷新 / 退出
* **设置窗口**：画面切换、亮度、刷新间隔、API Token、实时预览
* **离线可跑**：没填 Token 时显示提示，不会崩
* **省带宽**：整帧只在首次发送，之后只发变化的矩形（RCF0）；场景切换实测 0.72s → 0.32s
* **切换动效**：通用页可选 网格 / 细网格 / 整体替换 / 淡入 / 压暗淡入 / 溶解，淡入/压暗/溶解支持三档速度
* **自动重连**：拔插/休眠恢复后自动重新连接
* **心跳保活**：后台每秒 HBT0，屏幕不会自己熄
* **首次引导**：三步向导（检测设备 → 填 Token → 选画面）
* **开机自启**：macOS LaunchAgent / Linux autostart / Windows 注册表
* **Token 存钥匙串**：macOS 钥匙串、Linux Secret Service，读不到才回退配置文件
* **空状态提示**：没设备、没 Token 时窗口里有明确提示和跳转

## 安装

### 预编译版本

到 [Releases](https://github.com/yuge-hk/matrixplanet-app/releases) 下载：

- macOS：解压 `MatrixPlanet.app`；**未签名**，首次右键「打开」或
  `xattr -dr com.apple.quarantine MatrixPlanet.app`
- Windows：解压后先用 Zadig 给 `1209:0001` 装 WinUSB 驱动，再运行 exe
- Linux：解压，装 `libusb-1.0-0`，复制 udev 规则后运行

### 从源码

需要 Python 3.9+。

```bash
git clone https://github.com/yuge-hk/matrixplanet-app
cd matrixplanet-app
python3 -m venv .venv
.venv/bin/pip install -e .
```

macOS / Linux 还需要 libusb：

```bash
brew install libusb                 # macOS
sudo apt install libusb-1.0-0       # Debian/Ubuntu
```

Linux 普通用户还需要 udev 规则，见驱动仓库的
[`udev/99-matrixplanet.rules`](https://github.com/yuge-hk/matrixplanet-lcd/blob/main/udev/99-matrixplanet.rules)。

## 获取 Todoist Token

1. 打开 <https://app.todoist.com/app/settings/integrations/developer>
2. 复制 **API token**
3. 在画面列表里**右键「Todoist 待办」→ 画面设置…**，粘贴 Token，点「测试连接」，保存

Token 等密钥按「系统钥匙串 → Windows DPAPI → 配置文件」的顺序存储：

| 平台 | 后端 |
|---|---|
| macOS | 钥匙串（`security`） |
| Windows | DPAPI（绑定当前用户） |
| Linux | Secret Service（`secret-tool`） |
| 可选 | 装 `keyring` 后三端统一走它 |

都不可用时才回退到 `config.json`（权限 600），「通用」页会显示当前用的是哪种。

## 运行

```bash
.venv/bin/python -m matrixplanet --show
```

不带 `--show` 时只驻留托盘；点托盘图标或菜单里的「设置…」打开窗口。
关闭窗口只是隐藏，退出请用托盘菜单或 ⌘Q。

### 快捷键

| 快捷键 | 作用 |
|---|---|
| ⌘, | 打开设置 |
| ⌘R | 立即刷新 |
| ⌘Q | 退出 |

## 行情

内置「行情」画面，添加后在右键菜单里设置：

| 字段 | 说明 |
|---|---|
| 样式 | 列表（底部走势）/ 聚焦 / 卡片 / 表格 / 指数 / 列表+走势 |
| 行数 | 列表和表格生效，4–6 行 |
| 颜色 | 红涨绿跌 / 绿涨红跌 / 单色 |
| 列表底部走势 | 列表样式下，用空白区域画第一只的日内线 |
| 自选代码 | `sh600519` / `hk00700` / `usAAPL` / `crypto:BTC`，逗号分隔 |
| 指数列表 | 指数样式使用：上证 / 深证 / 创业板 / 恒生 / 纳斯达克 / 比特币 |
| Binance 代理 | `http://127.0.0.1:7890` 或 `socks5://127.0.0.1:1080`，留空直连 |
| 行情刷新 | 5–300 秒，带缓存，失败保留上一次数据 |
| 翻页间隔 | 超过一屏自动翻页 |

六种样式的定位：

| 样式 | 适合 |
|---|---|
| 列表 | 默认，4–6 只 + 底部日内走势 |
| 聚焦 | 只盯一只，价格最大 + 走势线 |
| 卡片 | 2×2，拍照/远看最清楚 |
| 表格 | 等宽对齐，一屏 4–6 行，极客风 |
| 指数 | 看大盘而不是个股 |
| 列表+走势 | 每行右侧一条迷你走势线 |

股票走腾讯免费接口（无需 Key），加密货币走 Binance（国内网络通常需要代理；
SOCKS5 需要 `pip install PySocks`）。数据为延时行情，仅供参考，商用请使用
有授权的数据源。

## 轮播与自定义画面

设置窗口中间就是播放列表：

* 勾选「轮播」→ 按表格顺序循环；取消勾选 → 只显示第一行
* 同一画面可以加多个，列表里自动编号 `行情 1 / 行情 2 / 行情 3`，**每个的设置互相独立**
* `复制画面` 会把该画面的全部设置一起复制成新实例
* 拖拽排序；**右键**任意条目可以：
  * 画面设置…
  * 设为当前显示
  * 停留时间 ▸ 5/10/15/30/60/120 秒
  * 复制画面（连同设置）/ 上移 / 下移 / 删除
* 改动即时生效并自动保存，也可以手动点「保存」
* **画面设置带实时预览**：改样式/代码/代理时，右侧预览 600ms 防抖后重绘（后台线程，不卡界面；行情首次拉取后走共享缓存）

内置 8 个画面，添加后右键「画面设置」就能配：

| 画面 | 内容 | 数据来源 |
|---|---|---|
| Todoist 待办 | 逾期 + 今天，按紧急度排序 | Todoist API |
| 时钟 | 大时间 + 星期 + 日期 | 本地 |
| 行情 | A/H/美 + 加密，6 种样式、自动翻页 | 腾讯 + Binance |
| 天气 | 实时温度、今日高低温、湿度、未来 3 天 | 中国天气网（城市名/代码） |
| 倒计时 | 最近事件倒计时，支持每年重复 | 本地 |
| 系统监控 | CPU/内存/磁盘/网速 + 开机时长 | 系统命令 |
| 月相 · 日出日落 | 月相圆盘、照度、月龄、日出日落、白天时长 | 本地计算 |
| 正在播放 | 封面 + 歌名/歌手/进度 | macOS Music/Spotify |

### 写自己的画面

`matrixplanet/scenes.py` 里的 `Scene` 就是一个类：

```python
from matrixplanet.scenes import Scene, register, canvas

@register
class Weather(Scene):
    key = "weather"          # 唯一 ID（存进配置）
    title = "天气"           # 设置里显示的名字
    interval = 60            # 可见时多久重画一次（秒）

    def render(self, ctx):
        img = canvas()       # 480x320 RGB
        ...
        return img
```

把文件放到：

| 系统 | 目录 |
|---|---|
| macOS | `~/Library/Application Support/matrixplanet/scenes/` |
| Linux | `~/.config/matrixplanet/scenes/` |
| Windows | `%APPDATA%\matrixplanet\scenes\` |

重启程序，它就会出现在「画面」下拉框里。完整例子见
[`examples/scene_stock.py`](examples/scene_stock.py)。插件报错不会影响主程序，
终端里会打印加载失败原因。

## 架构

```
matrixplanet/
├── core.py      # USB 传输、RGB565、脏矩形 diff
├── worker.py    # QThread：渲染 → 差异 → 发送，心跳/重连
├── scenes.py    # 480×320 画面（Todoist / 时钟）
├── todoist.py   # API v1 客户端（stdlib，无 requests）
├── quotes/      # 腾讯 / Binance 行情 + 缓存 + 代理
├── secrets_store.py  # 钥匙串 / DPAPI / 回退
├── autostart.py      # 开机自启
├── config.py    # JSON 配置
├── ui.py        # 托盘 + 设置窗口
└── app.py       # 入口
```

渲染和协议在后台线程，UI 只收 `QImage` 预览；USB 操作串行加锁，
心跳和推帧不会互相打断。

## 状态与路线图

- [x] 设备协议封装、整帧/局部刷新、亮度、心跳
- [x] Todoist 今日视图（逾期 + 今天）
- [x] 托盘 + 设置 + 预览
- [x] 仅展示，不做任务写回（勾选/完成仍在 Todoist 官方客户端操作）
- [x] 多画面轮播（顺序、停留时间可配置）
- [x] 场景插件接口
- [x] 内置行情画面（A/H/美 + 加密，自动翻页）
- [ ] 内置系统监控画面
- [x] 开机自启（LaunchAgent / autostart / 注册表）
- [x] 首次引导、钥匙串存 Token
- [ ] macOS 公证、Windows 安装包（含 WinUSB 驱动）、Linux AppImage
- [ ] 抽成独立协议包，直接依赖 matrixplanet-lcd

## 已知限制

- Windows 需要先用 WinUSB 绑定设备（官方安装包也会做这一步），当前版本
  只验证了 macOS。
- 屏幕是 320×480、RGB565，文字最小建议 14px，再小会糊。
- 使用的 VID/PID 是 pid.codes 的测试号，同 ID 的其他设备需要改 `core.py`。
- 屏幕仅用于展示：不支持在屏上完成任务，避免和官方客户端状态冲突。
- 行情来自免费接口，可能延时、限流或变更；商用请改用有授权的数据源。

## 许可证

MIT
