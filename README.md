# MatrixPlanet

**把 Todoist 放到 3.5 寸 USB 副屏上。** 基于 PySide6 的桌面程序，支持 macOS /
Windows / Linux，通过 libusb 直接驱动 CH552 方案的 320×480 小屏（协议见
[matrixplanet-lcd](https://github.com/yuge-hk/matrixplanet-lcd)）。

![预览](docs/preview.png)

## 功能

* **Todoist 今日视图**：逾期 + 今天，按紧急程度排序，显示项目、时间、优先级
* **托盘常驻**：显示设置 / 暂停 / 亮度 / 立即刷新 / 退出
* **设置窗口**：画面切换、亮度、刷新间隔、API Token、实时预览
* **离线可跑**：没填 Token 时显示提示，不会崩
* **省带宽**：整帧只在首次发送，之后只发变化的矩形区域（RCF0）
* **自动重连**：拔插/休眠恢复后自动重新连接
* **心跳保活**：后台每秒 HBT0，屏幕不会自己熄

## 安装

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
3. 粘到程序里的「API Token」输入框，点「测试」，再「保存」

Token 保存在 `~/Library/Application Support/matrixplanet/config.json`
（权限 600），后续版本会改存系统钥匙串。

## 运行

```bash
.venv/bin/python -m matrixplanet --show
```

不带 `--show` 时只驻留托盘；点托盘图标或菜单里的「设置…」打开窗口。

## 架构

```
matrixplanet/
├── core.py      # USB 传输、RGB565、脏矩形 diff
├── worker.py    # QThread：渲染 → 差异 → 发送，心跳/重连
├── scenes.py    # 480×320 画面（Todoist / 时钟）
├── todoist.py   # API v1 客户端（stdlib，无 requests）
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
- [ ] 完成/勾选任务（写回 Todoist）
- [ ] 多画面轮播（时钟/系统监控/行情）
- [ ] 开机自启
- [ ] macOS 公证、Windows 安装包（含 WinUSB 驱动）、Linux AppImage
- [ ] 抽成独立协议包，直接依赖 matrixplanet-lcd

## 已知限制

- Windows 需要先用 WinUSB 绑定设备（官方安装包也会做这一步），当前版本
  只验证了 macOS。
- 屏幕是 320×480、RGB565，文字最小建议 14px，再小会糊。
- 使用的 VID/PID 是 pid.codes 的测试号，同 ID 的其他设备需要改 `core.py`。

## 许可证

MIT
