# Changelog

## 0.1.0 — first public preview

### 画面
- Todoist 待办（今日 + 逾期，API v1）
- 时钟、倒计时（支持每年重复）
- 行情：A 股 / 港股 / 美股（腾讯）+ 加密货币（Binance），6 种样式、自动翻页、走势线
- 天气：中国天气网数据，内置 2572 个城市代码，支持城市名或代码
- 系统监控：CPU / 内存 / 磁盘 / 网速 / 开机时长（macOS + Linux）
- 月相 · 日出日落：本地计算，含月相圆盘与白天时长
- 正在播放：macOS Music / Spotify，封面 + 进度

### 程序
- 播放列表：拖拽排序、右键设置、设为当前显示、复制画面、同一画面多实例自动编号
- 每个画面实例独立设置，实时预览（后台线程 + 防抖）
- 切换动效：网格 / 细网格 / 整体替换 / 淡入 / 压暗淡入 / 溶解，后三者支持三档速度
- 16×16 网格脏区更新，场景切换 0.72s → 0.32s
- 屏幕亮度软件调光（固件 DIM0 无效）
- 托盘常驻、开机自启、快捷键（⌘, ⌘R ⌘Q）
- Token 存系统钥匙串 / Windows DPAPI / Secret Service，失败回退配置文件
- 首次引导（设备 → Token → 画面）

### 构建
- GitHub Actions 构建 macOS（arm64/x64）、Windows、Linux 产物
- macOS 未签名；Windows 需用 Zadig 绑定 WinUSB；Linux 需 udev 规则

### 已知限制
- 仅 macOS 实机验证，Windows/Linux 为代码支持、未实机测试
- 天气走第三方镜像，接口可能变化
- 行情为免费接口，延时/限流；商用需授权
- 仅展示，不写回 Todoist
- 设备使用 pid.codes 测试 PID，非官方支持
